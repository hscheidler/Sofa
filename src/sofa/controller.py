"""Linux lifecycle for one project-owned, explicitly configured Store workflow."""

import ctypes
import errno
import hashlib
import json
import os
import re
import select
import signal
import shutil
import socket
import sqlite3
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Mapping
from contextlib import ExitStack, closing, nullcontext, redirect_stderr
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .activity import activity, controller_log, log_path, new_step_log, prepare_step_logs, record, startup_banner
from .storage import StoreError
from . import model_pools, store_commit
from .gateway import next_utc_midnight, reset_in_reason
from .project import command, project_store
from .project_config import (WORKFLOWS, display_model, gateway_catalog, gateway_providers, ledger_path,
                             load_workflow, local_file, read_json, registry_document, selection, state_dir,
                             write_json)
from diwan import Ledger, MODEL_UNAVAILABLE, PROJECT_ACTOR as ACTOR, Refused, project_flat_rate_pin


PREFIX = "sofa:step:"
HOLD = "sofa:needs-inspection"
MAX_ATTEMPTS = 3
MAX_DEFERRALS = 5
# The cap on a refused (429) request's backoff. Doubling from 60 s, five attempts span ~17 minutes, so a
# lingering request (bounded by the route's request_timeout) clears well inside it.
DEFER_BACKOFF_CAP = 300
# How often one route re-reports that it sits at its catalogue cap. The gate can hold an item for many polls,
# and a per-poll event would bury the log the incident is diagnosed from.
ROUTE_SATURATED_SECONDS = 300


def deferral_reason(model, reason):
    """Name the model that refused, exactly once.

    The ledger re-read hands an already-labelled reason back through defer_model, so a second prefix would
    accumulate. A model-less step keeps the reason unchanged.
    """
    if not model or reason.startswith(f'{model}: '):
        return reason
    return f'{model}: {reason}'


def _deploy_module():
    """Load the optional deploy module without making controller import depend on it.

    The request action is this controller's to ask for, and a shipped module that names neither
    request entry left the safe point's gate silently shut with pending commits waiting
    (unverified-real-request-wiring). Attach the controller's named refusal in that one case, so
    the seam always resolves to a callable and the failure is recorded instead of staying mute.
    """
    import importlib
    module = importlib.import_module(".deploy", __package__)
    if getattr(module, "request_deploy", None) is None and getattr(module, "request", None) is None:
        setattr(module, "request_deploy", _deploy_request_fallback)
    return module


def _deploy_request_fallback(repo):
    """The request action a deploy module that names none is asked through.

    The controller cannot invent a launcher re-exec the install does not ship, and answering None
    left the safe point shut forever with no reason on record. A named refusal reaches the
    activity log and marks the deploy state failed, which is what an operator can act on.
    """
    raise Refused("deploy module has no request entry point")


def _deploy_entry(name):
    """One deploy entry point, or None when this host has no deploy support.

    A module-level name wins, so a host that pins the entry points drives the
    safe point without the deploy module; the lazily imported module is the
    fallback, so controller import never depends on deploy being installed. A
    missing entry point is None, never an attribute lookup that can escape as
    AttributeError from a tick.
    """
    local = globals().get(name)
    if callable(local):
        return local
    module = globals().get("deploy")
    if module is None:
        try:
            module = _deploy_module()
        except ERRORS:
            return None
    return getattr(module, name, None)


def _self_deploy_status(repo):
    """The six-key self-deploy block for status, with None when nothing is known yet."""
    block = {"after_merges": None, "pending_merges": None, "installed_revision": None,
             "deployed_revision": None, "target_revision": None, "state": None}
    try:
        settings = _deploy_entry("settings")
        if settings is not None:
            cfg, _template, _shared = load_workflow(repo)
            block["after_merges"] = settings(cfg)
        pending = _deploy_entry("pending")
        if pending is not None:
            block["pending_merges"] = pending(repo)
        read_state = _deploy_entry("read_state")
        recorded = (read_state(repo) if read_state is not None else {}) or {}
        if isinstance(recorded, dict):
            block["deployed_revision"] = recorded.get("revision", recorded.get("deployed_revision"))
            block["target_revision"] = recorded.get("target")
            block["state"] = recorded.get("state")
        installed = _deploy_entry("installed_revision")
        if installed is not None:
            block["installed_revision"] = installed()
    except Exception as exc:  # noqa: BLE001 - a status report must print even when the deploy probe faults
        # Status is what an operator runs on a project that is already broken. A deploy entry point that
        # raises - a config shape it does not expect (KeyError), a revision reader that faults - must still
        # return the six documented keys, with the unprobed ones None, never abort the report before stdout.
        # The probe is optional, so its fault is not the project's to report as a traceback. The same holds
        # for the activity write itself: a project whose log directory is gone must still get its report.
        try:
            activity("deploy.status_unavailable", reason=str(exc))
        except Exception:  # noqa: BLE001 - recording the probe fault must not become a second fault
            pass
    return block


def request_deploy(repo):
    """Ask the deploy module to re-exec the installed launcher."""
    deploy = _deploy_module()
    action = getattr(deploy, "request_deploy", None) or getattr(deploy, "request", None)
    if action is None:
        raise Refused("deploy module has no request entry point")
    return action(repo)


def _deploy_module_entry(name):
    """One deploy entry point read from the deploy module alone, or None.

    `_deploy_entry` prefers a controller-level name so a host can pin an entry point, and the controller's
    own `request_deploy` is such a name: asking it whether the deploy module can be asked would always
    answer yes, so a module with no request action would pass the safe point's gate and then wedge it.
    """
    module = globals().get("deploy")
    if module is None:
        try:
            module = _deploy_module()
        except ERRORS:
            return None
    return getattr(module, name, None)


def _deploy_request_action():
    """The deploy module's request action, or None when it exposes neither name."""
    return _deploy_module_entry("request_deploy") or _deploy_module_entry("request")


# How often the controller re-reconciles delivery cursor labels with the recorded next_step during a run (the
# launch path reconciles once; a runtime requeue or crash can drift them again).
CURSOR_RECONCILE_SECONDS = 120
# How often an idle controller probes the deploy module for a safe-point deploy. The probe loads and validates
# the workflow and counts deployable commits with git, so it belongs on a cadence beside the cursor reconcile
# instead of on every tick of an idle controller. The timer starts at 0, so a drained worker probes at once.
DEPLOY_PROBE_SECONDS = 2
# How often the controller replays or expires waiting gate decisions. The experiment loop and the decisions CLI
# call tick explicitly, but the controller also owns a live project: without this timer a gate whose deadline
# elapsed, or a decision persisted before its gate was resolved, stayed waiting forever in controller mode.
DECISIONS_TICK_SECONDS = 60
# The Store commit/push cadence. The first tick always evaluates because __init__ sets store_at to 0.
STORE_TICK_SECONDS = 60
REMEDIATE_INTERVAL_SECONDS = 60
REMEDIATE_BATCH = 5
# The pool pause a live controller clears on its own: `ledger_gate` retires every worker-less reservation and
# then clears this pause once no request is pending. While the controller is running and every pending request
# belongs to one of its active steps it is a wait, not a fault, so `sofa status` must not report it as one.
RECONCILED_PAUSE = "unreconciled provider request"


def provider_for(model=None, repo=None):
    """The provider name behind a model alias, else the provider of the last budget read."""
    if isinstance(model, str) and model:
        try:
            doc = registry_document()
            entry = doc.get("models", {}).get(model) if isinstance(doc, dict) else None
            if isinstance(entry, dict) and isinstance(entry.get("provider"), str) and entry["provider"]:
                return entry["provider"]
        except ERRORS:
            pass
    if repo is not None:
        try:
            from .provider_budget import cached
            budget = cached(repo)
            if isinstance(budget, dict) and isinstance(budget.get("provider"), str) and budget["provider"]:
                return budget["provider"]
        except ERRORS:
            pass
    return "unknown"


def planner_blocker_message(blocked, *, provider="unknown", spend_usd=None, hard_usd=None,
                            remaining_usd=None):
    """Human-readable blocker text that names the provider and distinguishes the two budget caps."""
    name = str(provider or "unknown")
    if blocked == "provider budget-exhausted":
        text = f"provider {name} budget-exhausted"
        if remaining_usd is not None:
            text += f" (last read: ${remaining_usd:.2f} remaining)"
        return text
    if blocked == "budget-exhausted":
        detail = []
        if spend_usd is not None and hard_usd is not None:
            detail.append(f"spent ${spend_usd:.2f} of ${hard_usd:.2f} hard limit")
        if remaining_usd is not None:
            detail.append(f"provider {name} has ${remaining_usd:.2f} remaining")
        else:
            detail.append(f"provider {name} credit is a separate limit")
        return "sofa ledger budget-exhausted (" + "; ".join(detail) + ")"
    return str(blocked)


def planner_blocker(*, paused, hold, reservation, current, pending):
    """What the planner health must report as a fault, or a falsey value when it must not.

    A pause the controller clears on its own is a wait, not a fault: `ledger_gate` retires every worker-less
    reservation and then clears the pause once nothing is pending. While the controller runs and every pending
    request belongs to one of its active steps, the pause is deliberate - the factory is not dispatching new work
    - and no operator action is needed. A pending request whose item is not an active step is a reservation the
    reconciler has not cleared, and stays a fault. `sofa status` must name what is wrong for every `ok: false`,
    and this is what decides whether there is anything wrong to name.
    """
    active = {s.get("issue") for s in (current or {}).get("active_steps", [])}
    if paused == RECONCILED_PAUSE and current and all(item in active for item in pending):
        paused = None
    return hold or (reservation and not current) or paused
NAMESPACE = ["unshare", "--user", "--map-current-user", "--pid", "--fork", "--kill-child=KILL", "--"]
ERRORS = (OSError, ValueError, ImportError, Refused, StoreError, sqlite3.Error, subprocess.SubprocessError)
SHUTDOWN_IN_PROGRESS = "shutdown in progress"


def planner_providers():
    """The registered-provider map planner health reports, read from the model registry.

    The registry is the one source of which providers serve which aliases, so health reports what is
    declared there rather than only the local router row. A read that fails is named in the activity
    log and reported as no map: a status report must stay readable when the registry is broken.
    """
    try:
        return dict(model_pools.providers(registry_document()) or {})
    except ERRORS as exc:
        activity("planner.providers_unavailable", error=str(exc))
        return {}


def workflow(path, repo):
    cfg, template, shared = load_workflow(repo)
    if "profile" in template or "planner" in template:
        from .project_planner import steps as planning_steps
        return planning_steps(repo, cfg, template)
    if set(template) != {"steps"} or not isinstance(template["steps"], dict) or not template["steps"]:
        raise ValueError("workflow must define a nonempty steps mapping")
    steps = template["steps"]
    for name, spec in steps.items():
        if not shared:
            if not isinstance(spec, dict) or "command" in spec or not isinstance(spec.get("action"), str):
                raise ValueError("project steps must reference an installed action, not an executable command")
            template = read_json(local_file(WORKFLOWS, spec.pop("action") + ".json"))
            actions = template.get("steps", {})
            if len(actions) != 1 or "command" not in next(iter(actions.values())):
                raise ValueError("expected a shared single-command action template")
            spec["command"] = next(iter(actions.values()))["command"]
        if not re.fullmatch("[a-z][a-z0-9-]{0,63}", name) or not isinstance(spec, dict) or set(spec) != {
                "type", "command", "timeout_seconds", "next"}:
            raise ValueError(f"invalid workflow step: {name}")
        argv = spec["command"]
        if (not isinstance(argv, list) or not argv or not all(isinstance(s, str) and "\0" not in s for s in argv)
                or not Path(argv[0]).is_absolute() or not Path(argv[0]).is_file() or not os.access(argv[0], os.X_OK)
                or Path(argv[0]).resolve().is_relative_to(repo)):
            raise ValueError(f"{name}: expected an installed executable outside the target repository")
        if (spec["type"] not in ("task", "chore", "bug", "feature") or type(spec["timeout_seconds"]) is not int
                or spec["timeout_seconds"] <= 0 or not (spec["next"] is None or
                isinstance(spec["next"], str) and spec["next"] in steps)):
            raise ValueError(f"{name}: invalid issue type, timeout or next step")
    for name in steps:
        seen = set()
        while name is not None:
            if name in seen:
                raise ValueError("workflow must terminate; cycle at " + name)
            seen.add(name)
            following = steps[name]["next"]
            if following and steps[following]["type"] != steps[name]["type"]:
                raise ValueError("successor must accept the same issue type: " + following)
            name = following
    return steps


def _store(repo):
    from .storage import Store
    return Store(repo)


def pull_request_backlog(records):
    """Count open pull-request work that is still actionable.

    Waiting gates and held items are excluded: an operator decision or an inspection hold must not stall
    every new task indefinitely. Active and queued reviews both count as current work in progress.
    """
    excluded = {HOLD, "sofa:waiting", "sofa:q-failed-work"}
    count = 0
    for row in records:
        if not isinstance(row, Mapping) or row.get("status") == "closed":
            continue
        labels = set(row.get("labels") or [])
        if "sofa:q-pull-request" in labels and not (labels & excluded):
            count += 1
    return count


def starts_new_work(name, spec):
    """Whether a step starts a new task instead of completing current work.

    Every planning, intake and scheduled-producer step starts work. In implementation, only the
    worktree step starts a new task; the remaining implement and validate-and-merge steps finish
    a task that already has a workspace or pull request.
    """
    process = str(spec.get("process") or "")
    cursor = str(spec.get("cursor") or name.rsplit(".", 1)[-1])
    if spec.get("delivery"):
        if process == "implement":
            return cursor == "worktree"
        return process != "validate-and-merge"
    return bool(process)


def step_selector(steps, name):
    """The (labels, exclude, type) a step's ready query uses. Shared by `ready` and the health count so a
    report and the dispatcher can never disagree about which items a step has."""
    spec = steps[name]
    excluded = [HOLD, "sofa:waiting"]
    if "queue" in spec:
        labels = ["sofa:q-"+spec["queue"]]
        if spec.get("first"):
            # An entry step matches the queue alone: no next-cursor label exists yet, and any stale one means
            # the item already advanced (or is a released task whose cursor the previous process reset).
            excluded.append("sofa:step-pending")
            excluded += ["sofa:next-"+s["cursor"] for s in steps.values() if s.get("cursor")]
        else:
            labels.append("sofa:next-"+spec["cursor"])
    else:
        labels = [PREFIX+name]
        excluded += [PREFIX+n for n in steps if n != name]
    # Planning queues are work-class-agnostic: an intake item filed as a chore, task or enhancement must
    # still reach its entry/classification step. Delivery steps keep their issue-type filter.
    type_ = spec["type"] if spec.get("delivery") or "process" not in spec else None
    return labels, excluded, type_


def ready(repo, env, steps, name, claim=False):
    labels, excluded, type_ = step_selector(steps, name)
    store = _store(repo)
    if claim:
        row = store.claim_ready(ACTOR, labels=labels, exclude=excluded, type=type_, step=name)
        return [row] if row else []
    return store.ready(labels=labels, exclude=excluded, type=type_, step=name)


def address(repo):
    return "\0sofa.project." + hashlib.sha256(os.fsencode(repo)).hexdigest()


def version(steps):
    # Order is significant: the first eligible configured step receives the slot.
    return hashlib.sha256(json.dumps(steps).encode()).hexdigest()


def profile_name(template):
    """The declared profile name, resolved by profile.py's one rule.

    A delegation seam, not a copy: this holds no key read and no default of its own, so the
    template-to-name contract stays in `sofa.profile.declared_profile_name`. It stays a module-level name
    because the controller's call sites are pinned to it by
    tests/sofa/test_worker_env_profile_guard.py::CallSiteUsesTheRuleTests, while the resolver is imported
    at call time so the site consults whatever `sofa.profile` currently exports.
    """
    from .profile import declared_profile_name
    return declared_profile_name(template)


def concurrency_limits(repo):
    """(delivery, classifier) worker caps from the active profile. The local classifier is a slow single
    slot; it gets its own worker so a classification turn never consumes a delivery slot."""
    try:
        from .project_config import load_workflow
        from .profile import load_profile
        _, template, _ = load_workflow(repo)
        # The declared name comes from profile_name, which delegates to profile.py's one resolver at call
        # time, so this site consults the shared rule instead of a copy kept here that could drift from it.
        # The Mapping normalization is project.declared_profile's own: a loader node wrapper keeps its
        # declared name, and a malformed template is not left to raise AttributeError into the (1, 1) the
        # guard below returns.
        name = profile_name(template if isinstance(template, Mapping) else {})
        if not name:
            # Absence handling stays this site's own: a keyless workflow sizes the factory at (1, 1)
            # rather than being refused, which is what this cap has always done.
            return 1, 1
        profile, _versions = load_profile(name=name)
        limits = profile["scheduling"]["concurrency"]
        delivery = max(1, int(limits["per_project"]))
        classifier = max(1, int(limits.get("classifier", 1)))
        try:
            from .pool_settings import classifier_override
            override = classifier_override(repo)
            if override is not None:
                classifier = max(1, int(override))
        except Exception:
            pass
        return delivery, classifier
    except Exception:
        return 1, 1


def concurrency(repo):
    """How many steps the controller may hold in flight, from the active profile: the delivery workers plus
    the dedicated classifier worker(s)."""
    delivery, classifier = concurrency_limits(repo)
    return delivery + classifier


def route_caps(repo):
    """Per-alias request caps from the model catalogue (the gateway's max_parallel_requests for an alias).

    The controller bounds in-flight work per alias with it: a step pinned to a route already serving its cap
    queues behind it, misses its deadline and dies as a TimeoutError although nothing was generated. Read
    lazily so a catalogue problem is a per-launch wait, never an import-time cycle.
    """
    from .project_config import route_parallel_caps
    caps = route_parallel_caps()
    try:
        from .pool_settings import apply_route_caps
        return apply_route_caps(repo, caps)
    except Exception:
        return caps


def our_peer(sock):
    _, uid, _ = struct.unpack("3i", sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
    if uid != os.getuid():
        raise PermissionError("controller socket belongs to a different user")


def send(sock, data):
    sock.sendall(json.dumps(data).encode() + b"\n")


def message(stream):
    line = stream.readline(65536)
    if not line:
        raise ConnectionResetError("controller closed the connection")
    if not line.endswith(b"\n"):
        raise ValueError("incomplete controller response")
    return json.loads(line)


def request(repo, action):
    # The old listener can exit with a status/stop request still in its accept queue.
    # Status is read-only; a repeated stop is addressed to the original controller PID.
    try:
        return exchange(repo, action)
    except (ConnectionResetError, BrokenPipeError):
        return exchange(repo, action)


def exchange(repo, action):
    with socket.socket(socket.AF_UNIX) as sock:
        sock.settimeout(5)
        try:
            sock.connect(address(repo))
        except ConnectionRefusedError:
            return None
        our_peer(sock)
        send(sock, action)
        if action != "status":
            sock.settimeout(None)  # A drain may legitimately take the full configured step deadline.
        with sock.makefile("rb") as stream:
            response = message(stream)
            if isinstance(action, dict) and action.get("watch") and response["state"] == "draining":
                for step in response["active_steps"]:
                    print(f"Waiting for {step['step']} on {step['issue']}. Press Ctrl-C to force shutdown.",
                          file=sys.stderr, flush=True)
                return message(stream)
            return response


def stop_controller(repo, current, force=False):
    if not current:
        return {"state": "already stopped"}
    target = {"pid": current["pid"]}
    try:
        result = request(repo, {**target, "stop": "force" if force else "shutdown", "watch": not force})
    except KeyboardInterrupt:
        print("Interrupting the active step and stopping its workers.", file=sys.stderr, flush=True)
        result = request(repo, {**target, "stop": "force"})
    return result or {"state": "stopped"}


def blocked_state(current):
    """The phrase a lifecycle caller must report instead of touching a draining controller, or None.
    Once a shutdown has begun, a second shutdown, a launch or a status reports this one phrase rather
    than re-driving the drain or describing a half-shut-down system."""
    if isinstance(current, dict) and current.get("state") in ("draining", SHUTDOWN_IN_PROGRESS):
        return SHUTDOWN_IN_PROGRESS
    return None


def launching(repo):
    """True while another process holds the project launch lock: a launch is between its first write
    and a ready controller. Status must not describe that half-built system as if it were stopped."""
    try:
        import fcntl
    except ImportError:  # A host without POSIX locks has no unix-socket controller to report on either.
        return False
    try:
        lock = state_dir(repo)/"launch.lock"
    except ERRORS:
        # An unresolvable per-project state path is not evidence of a launch in progress. Status reads this
        # before it prints, so raising here left `sofa status` with a traceback and no JSON report at all.
        return False
    if not lock.exists():
        return False
    with lock.open("a") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            return True
        fcntl.flock(handle, fcntl.LOCK_UN)
    return False


def _retry_attempt(label, prefix, *, issue, step):
    """The retry counter comes from a Store label, so a malformed suffix must not block the release."""
    suffix = label.removeprefix(prefix)
    if suffix.isdigit():
        return int(suffix)
    activity("retry.label.malformed", issue=issue, step=step, label=label)
    return 1


def _note_clause(label, value):
    """One note clause, even when the operator text carries a newline: each note stays one line per line read."""
    if value is None or value == "":
        return ""
    text = " ".join(str(value).split())
    return f"{label}: {text}" if text else ""


def failed_issue(repo, env, row, name, reason, *, forced=False, legacy=False, cause=None, progress=None,
                 limiting_resource=None, delay=None, model=None, budget_boost=None, pause_reason=None):
    """Release a failed step, naming why it failed and what limited it.

    The operator reads the issue.disposition event and the item note, not the step log: a cause, the last
    progress, the limiting resource and the pause reason given here must reach both, or a parked item looks
    like a bare failure with nothing to act on. The pacing `delay` reaches the event only: the note stays a
    one-line failure record, so a caller must not expect a "delay:" note clause.
    """
    iid = row["id"]
    guard, setting, remove, add = {}, {}, [], []
    if legacy:
        guard = {"assignee": None, "status": "open"}
        remove.append(HOLD)
    else:
        if row["status"] != "in_progress" or row.get("assignee") != ACTOR:
            raise ValueError("cannot release a step not owned by this controller: " + iid)
        guard = {"assignee": ACTOR, "status": "in_progress"}
        setting = {"assignee": None, "status": "open"}
    prefix = f"sofa:retry:{name}:"
    previous = [l for l in row.get("labels", []) if l.startswith(prefix)]
    count = 1
    if previous:
        label, = previous
        count += _retry_attempt(label, prefix, issue=iid, step=name)
        remove.append(label)
    if forced or count >= MAX_ATTEMPTS:
        add.append(HOLD)
        outcome = "held for inspection"
    else:
        add.append(prefix+str(count))
        outcome = "queued for retry"
    detail = "; ".join(part for part in (
        _note_clause("cause", cause),
        _note_clause("last progress", progress),
        _note_clause("limited by", limiting_resource),
        _note_clause("pause", pause_reason),
    ) if part)
    note = f"{reason}; attempt {count}/{MAX_ATTEMPTS}, {outcome}"
    if detail:
        note += "; " + detail
    current = row.get("notes") or ""
    setting["notes"] = (current + "\n" + note).strip("\n") if current else note
    _store(repo).update(iid, guard=guard, set=setting, remove=remove, add=add)
    # Only the facts actually given are carried: an absent fact stays absent instead of a None the reader
    # must interpret, and a caller that has none keeps the event shape it had before.
    visible = {"cause": cause, "progress": progress, "limiting_resource": limiting_resource, "delay": delay,
               "model": model, "budget_boost": budget_boost, "pause_reason": pause_reason}
    activity("issue.disposition", issue=iid, step=name, attempt=count, outcome=outcome, reason=reason,
             **{key: value for key, value in visible.items() if value is not None})


def reconcile_cursors(repo, env, steps):
    """The first delivery step is claimed by its queue alone, so a fresh task carries no ``sofa:next-*`` cursor;
    every later step is claimed by its cursor label, which the delivery projection keeps equal to
    ``metadata.sofa.next_step``. A crash, a forced stop or an operator requeue can leave a stale cursor beside the
    recorded one, or none where one is required; the controller then claims the wrong step and the worker refuses
    it as a lost claim, spending retries until the item is held. Before dispatch, make the labels agree with the
    record: the recorded ``next_step`` is the authority."""
    specs = [s for s in steps.values() if s.get("delivery") and s.get("cursor")]
    if not specs:
        return 0
    labels = {s["cursor"]: "sofa:next-" + s["cursor"] for s in specs}
    first = {s["cursor"] for s in specs if s.get("first")}
    by_cursor = {}
    for spec in specs:
        cursor = spec.get("cursor")
        if isinstance(cursor, str) and cursor and cursor not in by_cursor:
            by_cursor[cursor] = spec
    queues = {"sofa:q-" + s["queue"] for s in specs}
    known = set(labels.values())
    fixed = 0
    for row in _store(repo).list(status="open"):
        row_labels = set(row.get("labels", []))
        present = row_labels & known
        nxt = ((row.get("metadata") or {}).get("sofa") or {}).get("next_step")
        if not present and not (row_labels & queues):
            # An open task with a recorded delivery next_step but no queue label is orphaned:
            # no controller can ever claim it. Reattach it to its step's queue (and cursor) so it
            # can progress; leave operator waits, inspection holds and active claims alone.
            if (isinstance(nxt, str) and nxt in by_cursor and not row.get("assignee")
                    and "sofa:waiting" not in row_labels
                    and "sofa:needs-inspection" not in row_labels
                    and "sofa:q-failed-work" not in row_labels):
                spec = by_cursor[nxt]
                queue = spec.get("queue")
                if isinstance(queue, str) and queue:
                    added = ["sofa:q-" + queue]
                    cursor_label = None if nxt in first else labels.get(nxt)
                    if cursor_label and cursor_label not in row_labels:
                        added.append(cursor_label)
                    _store(repo).update(row["id"], add=added)
                    activity("cursor.reconciled", issue=row["id"], kept=[], removed=[],
                             requeued=added, next_step=nxt)
                    fixed += 1
            continue
        want = None if nxt in first else labels.get(nxt)
        keep = {want} if want else set()
        if present == keep:
            continue
        want_labels = [want] if (want and want not in present) else []
        _store(repo).update(row["id"], remove=sorted(present - keep), add=want_labels)
        activity("cursor.reconciled", issue=row["id"], kept=sorted(keep), removed=sorted(present - keep))
        fixed += 1
    return fixed


def reconcile_decisions(repo, env=None, steps=None):
    """Repair stale decision/native-gate pairs at launch and record every repaired pair.

    A waiting decision whose waiter closed or moved past human-gate, or a terminal decision behind an open
    native gate, keeps the item blocked out of its queue. ``decisions.tick`` is the one repair; this wrapper
    runs it before dispatch and emits an activity record naming both the waiter and the native gate.
    """
    store = repo if hasattr(repo, "issue") else _store(repo)
    from .decisions import tick
    repaired = tick(store)
    for entry in repaired:
        gates = list(entry.get("gates") or [])
        waiter = entry.get("waiter") or entry.get("id")
        gate = gates[0] if gates else (entry.get("id") if entry.get("waiter") else None)
        activity("decision.reconciled", waiter=waiter, gate=gate, gates=gates, state=entry.get("state"))
    return len(repaired)


def remember_research(repo, item, run):
    """Persist a failed or killed research attempt's inspection evidence onto its item.

    The step process records this when it exits on an exception, but a deadline kill skips that path, so the
    evidence lives only in the step log. Carry it forward either way so the next attempt of the same step is
    seeded with it and skips the commands it already ran."""
    from .research import research_carry
    if run is None or item.get("status") != "in_progress":
        return
    try:
        log = json.loads(run["pin"]).get("step_log")
    except (TypeError, ValueError):
        return
    digest = research_carry(log) if isinstance(log, str) and log else ""
    metadata = item.get("metadata") or {}
    if not digest or (metadata.get("sofa") or {}).get("research_carry") == digest:
        return
    metadata.setdefault("sofa", {})["research_carry"] = digest
    try:
        _store(repo).update(item["id"], metadata=metadata)
    except ERRORS:
        pass


def _planning_progress(run, reason):
    """How far a planning attempt got before it stopped.

    The failure policy decides what to do with the attempt; it can only do that from
    evidence. The run's state is the strongest evidence, and a failure that is not a
    provider or infrastructure fault is work evidence: the planner produced something
    and a check rejected it, so the attempt is near done and must not be held flat.
    """
    if run is not None and run["state"] == "publishing":
        return "near-done"
    from .failure import PROVIDER_FAULT_CLASSES, RETRYABLE_NON_WORK_CLASSES, classify
    if classify(reason) in RETRYABLE_NON_WORK_CLASSES | PROVIDER_FAULT_CLASSES:
        return "not-started"
    return "near-done"


def _policy_text(decision):
    """The policy's answer as text, without dropping the rest of its payload.

    The controller must not reduce a retry or reroute answer to a hold boolean: the
    text keeps every action the policy names, so the branch below can tell a near-done
    rerun from a hold or a paced retry.
    """
    if decision is None:
        return ""
    keys = ("action", "outcome", "decision", "disposition", "state")
    if isinstance(decision, str):
        values = [decision]
    elif isinstance(decision, dict):
        values = [str(decision[key]) for key in keys if decision.get(key) is not None]
        if decision.get("hold") is True:
            values.append("hold")
    else:
        values = [str(getattr(decision, key)) for key in keys if getattr(decision, key, None) is not None]
        if getattr(decision, "hold", False) is True:
            values.append("hold")
    return " ".join(values).strip().lower()


def _decision_holds(decision):
    """Whether the failure policy asked for an inspection hold."""
    words = set(_policy_text(decision).replace("_", "-").split())
    return bool(words & {"hold", "held", "park", "parked", "inspect", "needs-inspection"})


def _decision_reruns(decision):
    """Whether the policy answered with the near-done boosted rerun.

    Only this answer releases the item without a retry charge. A retry, reroute or
    hold answer is handled by the bounded paths, so its delay or target is not
    silently discarded by an immediate release.
    """
    words = set(_policy_text(decision).replace("_", "-").split())
    return bool(words & {"rerun", "re-run", "boost", "boosted"}) and not _decision_holds(decision)


def _policy_field(decision, key):
    """One named scalar from the policy's answer.

    The answer's delay or target is the part that paces the next dispatch. Keeping it only
    as prose in the note would still leave the item claimable at once, so the note and the
    disposition event carry it as a named field. A nested value is dropped: only scalars
    pace a retry.
    """
    if isinstance(decision, dict):
        value = decision.get(key)
    else:
        value = getattr(decision, key, None)
    if value is None or isinstance(value, (dict, list, tuple)):
        return None
    return str(value)[:120]


def _planning_count(row, name, kind):
    prefix = f"sofa:{kind}:{name}:"
    counts = [int(label[len(prefix):]) for label in row.get("labels", [])
              if label.startswith(prefix) and label[len(prefix):].isdigit()]
    return max(counts, default=0)


def _planning_reruns(row, name):
    return _planning_count(row, name, "planning-rerun")


def _planning_defers(row, name):
    return _planning_count(row, name, "deferred")


def _planning_decision(reason, *, run, row, step):
    """Ask the failure policy what this planning failure means.

    `failure_policy.decide` is keyword-only. The accumulated rerun/deferral count is
    the attempt the policy sees, so a repeatedly released near-done item cannot be
    reported as a first attempt forever.
    """
    from . import failure, failure_policy
    near_done = _planning_progress(run, reason) == "near-done"
    used = _planning_reruns(row, step) + _planning_defers(row, step)
    return failure_policy.decide(
        error_class=failure.classify(reason),
        progress=1 if near_done else 0,
        usage_fraction=min(1.0, used / MAX_ATTEMPTS) if near_done else None,
        attempt=used + 1,
        retry={"reason": reason},
    )


def _defer_planning_failure(repo, env, row, name, reason, progress, decision):
    """Defer a not-started planning failure without charging a retry.

    A provider or infrastructure fault is not the item's fault. The deferral is
    bounded by MAX_DEFERRALS, and the policy text stays on the note so a retry delay
    or reroute answer is not lost without trace.
    """
    prefix = f"sofa:deferred:{name}:"
    previous = [label for label in row.get("labels", []) if label.startswith(prefix)]
    count = _planning_defers(row, name) + 1
    if count > MAX_DEFERRALS:
        failed_issue(repo, env, row, name, reason, cause="planning deferred", progress=progress,
                     limiting_resource=f"MAX_DEFERRALS={MAX_DEFERRALS}")
        return
    note = f"Planning paused: {reason}; deferred {count}/{MAX_DEFERRALS}; no retry charged"
    text = _policy_text(decision)
    if text:
        note += f"; policy: {text[:200]}"
    delay = _policy_field(decision, "delay")
    if delay:
        note += f"; delay: {delay}"
    current = row.get("notes") or ""
    _store(repo).update(row["id"], guard={"assignee": ACTOR, "status": "in_progress"},
                        set={"assignee": None, "status": "open",
                             "notes": (current + "\n" + note).strip("\n") if current else note},
                        remove=previous, add=[prefix + str(count)])
    activity("issue.disposition", issue=row["id"], step=name, outcome="deferred", reason=reason,
             progress=progress, attempt=count, no_retry_charged=True, delay=delay)


def _release_planning_failure(repo, row, name, reason, decision):
    """Release a near-done planning item for one bounded fresh attempt.

    Each release is recorded on the row, so the next recovery sees the accumulated
    count; the item parks once MAX_ATTEMPTS releases have been spent.
    """
    iid = row["id"]
    rerun_prefix = f"sofa:planning-rerun:{name}:"
    previous = [label for label in row.get("labels", []) if label.startswith(rerun_prefix)]
    count = _planning_reruns(row, name) + 1
    stale = [label for label in row.get("labels", [])
             if label == HOLD or label.startswith((f"sofa:retry:{name}:", f"sofa:deferred:{name}:"))]
    stale += previous
    note = f"Planning failure; released for a fresh attempt {count}/{MAX_ATTEMPTS}: {reason}"
    text = _policy_text(decision)
    if text:
        note += f"; policy: {text[:200]}"
    current = row.get("notes") or ""
    _store(repo).update(iid, guard={"assignee": ACTOR, "status": "in_progress"},
                        set={"assignee": None, "status": "open",
                             "notes": (current + "\n" + note).strip("\n") if current else note},
                        remove=sorted(set(stale)), add=[rerun_prefix + str(count)])
    activity("issue.disposition", issue=iid, step=name, outcome="released for a fresh attempt",
             reason=reason, progress="near-done", attempt=count)


def recover_planning_attempt(repo, env, steps, *, active=None, reason="worker stopped before completion",
                             forced=False, step_log=None):
    if not any("queue" in s for s in steps.values()):
        return
    ledger = Ledger(ledger_path(repo))
    with ledger.transaction() as db:
        query = "SELECT id,item,pin,state,report FROM runs WHERE state NOT IN ('done','failed','cancelled')"
        run = db.execute(query+" AND item=?", (active[0],)).fetchone() if active else db.execute(query).fetchone()
        paused, = db.execute("SELECT paused FROM pool").fetchone()
        held = db.execute("SELECT key FROM holds LIMIT 1").fetchone()
    if run:
        pin = json.loads(run["pin"])
        iid, name = run["item"], pin.get("process", "")+"."+pin["step"]
        if not project_flat_rate_pin(pin) or name not in steps or (active and active != (iid, name)):
            raise Refused("outstanding reservation does not match this project workflow")
        if run["state"] == "publishing":
            if pin.get("process") in ("implement", "validate-and-merge"):
                # The implementation worker persists its projection before it finalizes the run, so a
                # publishing delivery run only needs its ledger settled, not the planning projection replayed.
                ledger.published(run["id"])
            else:
                from .project import serving
                from .project_planner import LocalTraces
                from .runner import publish
                with serving(repo, env) as store:
                    row = store.issue(iid)
                    if row["status"] != "in_progress" or row.get("assignee") != ACTOR:
                        # The worker died before it claimed and projected, so there is no projection to
                        # replay: discard the attempt and let the item be claimed and run again.
                        ledger.abandon(run["id"], reason)
                        activity("step.reservation_retired", issue=iid, step=name, run=run["id"], reason=reason)
                        return None
                    publish(ledger, store, LocalTraces(state_dir(repo)), run["id"])
            activity("step.publication_replayed", issue=iid, step=name, run=run["id"])
            return "step.completed", None
    elif active:
        iid, name = active
    else:
        return
    from .failure import (PROVIDER_FAULT_CLASSES, PROVIDER_TIMEOUT, RETRYABLE_NON_WORK_CLASSES,
                          classify, read_worker_error)
    unavailable = run["report"] if run and (run["report"] or "").startswith(MODEL_UNAVAILABLE) else None
    if unavailable is None and step_log:
        # The worker's last error line decides whether its exit is a provider/model-class fault or the
        # item's fault. Pre-inference, timeout and output-contract failures belong to the model call, not
        # the candidate: the item defers without charging a retry, while the pending request is retired as
        # interrupted (cost 0) below and its pause clears. Configuration/budget faults fail fast at the
        # controller: the item is released without a retry and the provider is paused with an alarm.
        refusal = read_worker_error(step_log)
        if refusal and classify(refusal) in RETRYABLE_NON_WORK_CLASSES | PROVIDER_FAULT_CLASSES:
            unavailable = refusal
    if (unavailable is None and reason
            and any(word in str(reason).lower() for word in ("deadline", "timeout", "timed out", "forced shutdown"))
            and classify(reason) == PROVIDER_TIMEOUT):
        # A deadline/forced kill leaves no worker.error line; the controller's own timeout wording is evidence.
        unavailable = reason
    failure_class = classify(unavailable) if unavailable else "interrupted"
    blocker = held[0] if held else (None if run and paused == "unreconciled provider request" else paused)
    blocker = blocker or unavailable
    # Store first: if the controller dies before retirement, boot sees an already released issue.
    try:
        row = _store(repo).issue(iid)
    except ERRORS as exc:
        # The work item was deleted or purged: its reservation is meaningless, so retire it and move on
        # instead of blocking every later launch on a record that no longer exists.
        if "not found" not in str(exc) and "no such issue" not in str(exc):
            raise
        if run:
            ledger.retire_local_attempt(run["id"], "work item no longer exists: " + iid)
            activity("step.reservation_retired", issue=iid, step=name, run=run["id"], reason="work item missing")
        return None
    # A killed research attempt leaves its inspection evidence only in its step log: the process records it
    # itself on an exception, but a deadline kill skips that path (the common case for the slow local
    # classifier). Carry it forward either way so the next attempt resumes instead of re-running every command.
    remember_research(repo, row, run)
    if row["status"] == "in_progress" and row.get("assignee") == ACTOR:
        if blocker and not forced:
            # A transient refusal does not consume a corrective attempt, and it does not hold the item either.
            # A deferral is the provider or gateway being unavailable — a rate-limit on the shared key, a
            # routing 404, an upstream 5xx, a credit reset, or a lingering unreconciled request: nothing was
            # generated, the item is not at fault, the model backoff paces the retry, and the unavailable model
            # is surfaced on the controller status. Holding the item for a provider outage blamed healthy items
            # for something they did not do; the item keeps its place in the queue. A refusal that IS the item's
            # fault (a reservation or model-cap breach) takes the failure path below instead, where MAX_ATTEMPTS
            # bounds it.
            prefix = f"sofa:deferred:{name}:"
            previous = [l for l in row.get("labels", []) if l.startswith(prefix)]
            match = re.search(r"(\d+)$", previous[0]) if previous else None
            count = (int(match[1]) if match else 0) + 1
            if failure_class in PROVIDER_FAULT_CLASSES:
                note = f"Provider fault ({failure_class}): {blocker}; deferred {count}; no retry charged"
            else:
                note = f"Planning paused: {blocker}; deferred {count}; no retry charged"
            current = row.get("notes") or ""
            _store(repo).update(iid, guard={"assignee": ACTOR, "status": "in_progress"},
                                set={"assignee": None, "status": "open",
                                     "notes": (current + "\n" + note).strip("\n") if current else note},
                                remove=previous, add=[prefix + str(count)])
        else:
            if run is None or forced:
                failed_issue(repo, env, row, name, reason, forced=forced)
            else:
                progress = _planning_progress(run, reason)
                decision = _planning_decision(reason, run=run, row=row, step=name)
                reruns = _planning_reruns(row, name)
                if _decision_holds(decision):
                    # A hold answer parks at any progress: the policy asked for inspection, and the
                    # near-done boost must not overrule it.
                    failed_issue(repo, env, row, name, reason, forced=forced, cause="planning",
                                 progress=progress)
                elif progress != "near-done":
                    if "reroute" in _policy_text(decision):
                        failed_issue(repo, env, row, name, reason, forced=forced,
                                     cause="planning reroute", progress=progress,
                                     delay=_policy_field(decision, "delay"))
                    else:
                        _defer_planning_failure(repo, env, row, name, reason, progress, decision)
                elif _decision_reruns(decision) and reruns < MAX_ATTEMPTS:
                    _release_planning_failure(repo, row, name, reason, decision)
                elif _decision_reruns(decision):
                    # The near-done release is bounded: a planning item that keeps failing on work
                    # evidence parks for inspection after MAX_ATTEMPTS releases instead of spending
                    # a full model run on every recovery.
                    failed_issue(repo, env, row, name, reason, forced=forced, cause="planning",
                                 progress=progress, limiting_resource=f"MAX_ATTEMPTS={MAX_ATTEMPTS}")
                else:
                    # A near-done attempt the policy did not answer with the boosted rerun keeps the
                    # policy's pacing instead of being released immediately. The delay is read from the
                    # issue.disposition event, never from the note.
                    failed_issue(repo, env, row, name, reason, forced=forced, cause="planning",
                                 progress=progress, delay=_policy_field(decision, "delay"))
    elif (not active and row["status"] == "open" and not row.get("assignee") and HOLD in row.get("labels", [])
          and (row.get("notes") or "").splitlines()[-1:] == [f"Sofa step {name} exited 1; inspect before retrying"]):
        failed_issue(repo, env, row, name, reason, legacy=True)
    elif active:
        # A worker may exit after it committed its projection or released a claim. Never change it again.
        print(f"{reason}: {iid} no longer claimed; leaving issue unchanged", file=sys.stderr, flush=True)
    if run:
        if unavailable and failure_class in RETRYABLE_NON_WORK_CLASSES | PROVIDER_FAULT_CLASSES:
            ledger.retire_local_attempt(run["id"], unavailable, error=unavailable, error_class=failure_class)
        else:
            ledger.retire_local_attempt(run["id"], reason)
        activity("step.reservation_retired", issue=iid, step=name, run=run["id"], reason=unavailable or reason)
    if unavailable and not forced:
        outcome = "step.provider_fault" if failure_class in PROVIDER_FAULT_CLASSES else "step.deferred"
        return outcome, unavailable
    return "step.failed", reason


def displayed_status(result):
    """Copy a status report with its public model labels resolved to configured upstream names.

    ``Worker.info`` keeps the routing alias so route admission, deferrals and ledger history stay
    keyed by the id the ledger recorded. The public report resolves historical gateway aliases through
    the configured catalog, so ``sofa status`` names the model actually served rather than a retired
    alias; an unknown model is left unchanged for the same reason the dashboard leaves it literal.
    """
    if not isinstance(result, Mapping):
        return result
    catalog = gateway_catalog()
    displayed = dict(result)
    active = displayed.get("active_steps")
    if isinstance(active, list):
        entries = []
        for entry in active:
            if isinstance(entry, Mapping):
                entry = dict(entry)
                if entry.get("model"):
                    entry["model"] = display_model(entry["model"], catalog)
            entries.append(entry)
        displayed["active_steps"] = entries
    health = displayed.get("health")
    if isinstance(health, Mapping):
        health = dict(health)
        planner = health.get("planner")
        if isinstance(planner, Mapping) and planner.get("model"):
            planner = dict(planner)
            planner["model"] = display_model(planner["model"], catalog)
            health["planner"] = planner
        displayed["health"] = health
    return displayed


def diagnostics(repo, env, path, current, *, prepared=None, progress=lambda msg: None):
    health = {}
    try:
        if prepared is None:
            # Read-only: open the existing store and refuse a missing one instead of creating it.
            project_store(repo, env, initialize=False)
        health["ottoman"] = {"ok": True}
    except ERRORS as exc:
        health["ottoman"] = {"ok": False, "error": str(exc)}
    count = None
    try:
        steps = prepared if prepared is not None else workflow(path, repo)
        if current and current.get("workflow_version") and version(steps) != current["workflow_version"]:
            raise ValueError("workflow changed on disk; drain and relaunch to apply it")
        health["workflow"] = {"ok": True}
    except ERRORS as exc:
        health["workflow"] = {"ok": False, "error": str(exc)}
        steps = None
    try:
        from . import gateway_admin
        binding = gateway_admin.load_binding()
        served = gateway_admin.probe(binding["endpoint"], headers=gateway_admin.auth_headers(binding))
        health["gateway"] = {"ok": served is not None, "endpoint": binding["endpoint"],
                             "providers": gateway_providers()}
        if served is None:
            health["gateway"]["error"] = "not reachable"
    except ERRORS as exc:
        health["gateway"] = {"ok": False, "error": str(exc)}
    try:
        # The budget belongs to the provider, not the project: report the last remaining credit the controller
        # read from OpenRouter (status never calls the network).
        from .provider_budget import cached
        budget = cached(repo)
        if budget:
            remaining_usd = budget.get("remaining_usd")
            health["budget"] = {"ok": remaining_usd is None or remaining_usd > 0,
                                "provider": budget.get("provider", "openrouter"),
                                "remaining_usd": remaining_usd, "limit_usd": budget.get("limit_usd"),
                                "spend_usd": budget.get("spend_usd"), "at": budget.get("at")}
            if health["budget"]["ok"] is False:
                health["budget"]["error"] = "provider credit exhausted: $%.4f remaining" % remaining_usd
        else:
            health["budget"] = {"ok": True, "provider": "openrouter", "note": "not read yet"}
    except ERRORS as exc:
        health["budget"] = {"ok": True, "provider": "openrouter", "note": "unreadable: " + str(exc)}
    try:
        db = ledger_path(repo)
        if not db.is_file():
            raise ValueError("no ledger: " + str(db))
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro", uri=True)) as conn:
            soft, hard, period, paused, reset_at = conn.execute(
                "SELECT soft, hard, period, paused, reset_at FROM pool").fetchone()
            runs = dict(conn.execute("SELECT state, count(*) FROM runs GROUP BY state").fetchall())
            holds = [row[0] for row in conn.execute("SELECT key FROM holds")]
            # A pending request is spend the provider may have charged but Sofa has not settled. Which items own
            # them is what distinguishes a live in-flight call from a wedged reservation (see the planner block).
            pending = [row[0] for row in conn.execute(
                "SELECT DISTINCT runs.item FROM requests JOIN runs ON runs.id = requests.run "
                "WHERE requests.state='pending'")]
            spend_pico, = conn.execute(
                "SELECT COALESCE(SUM(requests.cost),0) FROM requests JOIN runs ON runs.id = requests.run "
                "WHERE runs.period=?", (period,)).fetchone()
        health["diwan"] = {"ok": True, "path": str(db), "soft": soft, "hard": hard, "period": period,
                           "soft_usd": (soft or 0) / 1e12, "hard_usd": (hard or 0) / 1e12,
                           "spend_usd": (spend_pico or 0) / 1e12,
                           "paused": paused, "reset_at": reset_at, "runs": runs, "holds": holds,
                           "pending_items": pending}
    except ERRORS as exc:
        health["diwan"] = {"ok": False, "error": str(exc)}
        pending = []
    if steps and any("queue" in spec for spec in steps.values()):
        try:
            from .project_planner import InventoryUnavailable, health as planner_health
            progress("Checking OpenCode on PATH")
            if not shutil.which("opencode", path=env["PATH"]):
                raise Refused("install OpenCode or put opencode on PATH")
            progress("Checking the configured model inventory and the planning ledger for reservations or holds")
            from .research import RESEARCH_STEPS
            research = any(s.get("cursor") in RESEARCH_STEPS for s in steps.values())
            if research:
                progress("Checking approval for source research and the offline read-only shell")
            pool = next((s["slots"] for s in steps.values() if s.get("slots")), [])
            availability = {}
            for slot in pool or [None]:
                try:
                    model, paused, reservation, hold = planner_health(repo, research=research, slot=slot)
                except InventoryUnavailable as exc:
                    if not pool:
                        raise
                    availability[slot] = {"ok": False, "error": str(exc)}
                else:
                    availability[model] = {"ok": True}
            if not any(m["ok"] for m in availability.values()):
                raise Refused("no available classification slots: " + json.dumps(availability))
            # A pause with no orphaned request is the controller's own to clear: `ledger_gate` retires every
            # worker-less reservation and then clears the pause once nothing is pending. Report it, but do not
            # fail the planner health for a wait nobody must inspect; a pending request whose item is not an
            # active step is a wedge the reconciler has not cleared, and stays a fault.
            if blocked := planner_blocker(paused=paused, hold=hold, reservation=reservation,
                                          current=current, pending=pending):
                budget = health.get("budget") if isinstance(health.get("budget"), dict) else {}
                diwan = health.get("diwan") if isinstance(health.get("diwan"), dict) else {}
                provider = budget.get("provider") or provider_for(None, repo)
                remaining = budget.get("remaining_usd")
                label = planner_blocker_message(
                    blocked, provider=provider, spend_usd=diwan.get("spend_usd"),
                    hard_usd=diwan.get("hard_usd"),
                    remaining_usd=remaining if isinstance(remaining, (int, float)) else None)
                raise Refused(f"inspect planning ledger: {label}")
            health["planner"] = {"ok": True, "model": pool[0] if pool else model}
            if paused:
                health["planner"]["paused"] = paused
                health["planner"]["note"] = ("the controller reconciles this pause on its own; "
                                             "no operator action is needed")
            if pool:
                health["planner"]["classification_pool"] = availability
            providers = planner_providers()
            if providers:
                health["planner"]["registered_providers"] = providers
        except ERRORS as exc:
            health["planner"] = {"ok": False, "error": str(exc)}
    if steps and health["ottoman"]["ok"]:
        try:
            progress("Checking eligible Store issues, controller claims and inspection holds")
            store = _store(repo)
            records = store.records()
            # One scan answers every count below. `ready` per step re-read the whole store each time (33 scans,
            # ~194s on the 9p-mounted store), which is what made `sofa status` take minutes.
            count = 0
            for name in steps:
                labels, excluded, type_ = step_selector(steps, name)
                count += len(store.ready_from(records, labels=labels, exclude=excluded, type=type_))
            claims = [r for r in records if r.get("status") == "in_progress" and r.get("assignee") == ACTOR]
            held = [r for r in records if HOLD in (r.get("labels") or [])]
            health["queue"] = {"ok": True}
            if not current and claims:
                ids = [r["id"] for r in claims]
                health["queue"] = {"ok": False, "orphaned_claims": ids,
                                   "error": "orphaned claims from a stopped controller: " + ", ".join(ids)}
            if held:
                ids = [r["id"] for r in held]
                items = []
                for row in held:
                    notes = [line.strip() for line in str(row.get("notes") or "").splitlines()
                             if line.strip()]
                    sofa = ((row.get("metadata") or {}).get("sofa") or {}) if isinstance(row, dict) else {}
                    reason = notes[-1] if notes else str(sofa.get("park_reason") or "")
                    items.append({"id": str(row.get("id") or ""),
                                  "title": str(row.get("title") or row.get("id") or ""),
                                  "reason": reason})
                summary = "; ".join(
                    f"{item['title']} [{item['id']}]" + (f": {item['reason']}" if item["reason"] else "")
                    for item in items[:3])
                if len(items) > 3:
                    summary += f"; and {len(items) - 3} more"
                health["interrupted_or_failed"] = {
                    "ok": False, "issues": ids, "items": items,
                    "error": f"{len(items)} item(s) held for inspection after repeated failures: {summary}"}
        except ERRORS as exc:
            health["queue"] = {"ok": False, "error": str(exc)}
            count = None
    result = dict(current or {})
    result.setdefault("state", "stopped")
    result.setdefault("active_steps", [])
    result.setdefault("uptime_seconds", 0)
    controller_error = result.get("error")
    if not controller_error and result["state"] == "unresponsive":
        controller_error = "controller did not answer"
    health["controller"] = {"ok": not controller_error,
                            "running": None if result["state"] == "unresponsive" else bool(current)}
    if controller_error:
        health["controller"]["error"] = controller_error
    logdir = repo/".sofa"/"logs"
    logs = {"log": str(logdir/"controller.log"), "step_logs": str(logdir/"steps")}
    try:
        private = state_dir(repo)
        if not current and (private/"last-logs.json").exists():
            logs = read_json(local_file(private, "last-logs.json"))
    except ERRORS:
        # The transcript paths are the last thing status assembles before it returns; an unresolvable state
        # directory must degrade to the default log paths, never abort the report that names the fault.
        pass
    if steps and count is not None:
        # `ready` counts every step's eligible issues; the report counts the implementation queue's label.
        # Expose the queue-wide breakdown so the two numbers cannot be read as a contradiction.
        try:
            queued = [r for r in records if "sofa:q-ready-for-implementation" in (r.get("labels") or [])]
            claimed = sum(1 for r in queued if r["status"] == "in_progress")
            claimable = len(store.ready_from(records, labels=["sofa:q-ready-for-implementation"], type="task"))
            result["ready_detail"] = {"eligible_across_steps": count,
                                      "ready_for_implementation": {
                                          "labeled": len(queued), "in_progress": claimed,
                                          "claimable": claimable,
                                          "blocked": max(0, len(queued) - claimed - claimable)}}
        except ERRORS:
            pass
    for name, block in health.items():
        # Every unhealthy entry names what is wrong, so a reader never sees ok:false without a reason.
        if isinstance(block, dict) and block.get("ok") is False and not block.get("error"):
            block["error"] = "unhealthy: " + name
    if "quality_scan" not in result:
        try:
            from .quality import active_scan_status
            quality_scan = active_scan_status(repo)
            if quality_scan:
                result["quality_scan"] = quality_scan
        except Exception:  # noqa: BLE001 - optional scan state must not break diagnostics
            pass
    try:
        from .dashboard_runtime import status as dashboard_status
        dashboard = dashboard_status(repo)
    except Exception as exc:  # noqa: BLE001 - dashboard state is auxiliary status, never a status failure
        dashboard = {"state": "unknown", "pid": None, "port": None, "url": "", "error": str(exc)}
    return displayed_status(dict({**logs, **result}, project=str(repo), config=str(path),
                                 workflow=str(selection(repo)[1]) if steps else None,
                                 ready=count, health=health, self_deploy=_self_deploy_status(repo),
                                 dashboard=dashboard))


@dataclass
class Worker:
    info: dict
    deadline: float
    retries: list
    process: subprocess.Popen | None = None

    def cancel(self):
        if self.process is not None and self.process.poll() is None:
            self.process.kill()
            self.process.wait()


class Controller:
    def __init__(self, repo, env, steps):
        self.repo, self.env, self.steps = repo, env, steps
        self.started = time.monotonic()
        self.workers = {}
        self.unavailable = {}
        self.pool_models = {m for s in steps.values() for m in s.get("slots", [])}
        self.daily_requests = {m: n for s in steps.values() for m, n in s.get("daily_requests", {}).items()}
        self.max_workers = max(1, int(env.get("SOFA_MAX_WORKERS") or 1))
        # The catalogue's per-alias request cap (route_running/route_cap) is read on the first pinned route the
        # admission gate considers, never here: a Controller is built to answer status, and by tests, far more
        # often than it dispatches, so construction pays no catalogue I/O and cannot delay the instance claim
        # that notify() observes at launch. An unreadable or non-mapping catalogue leaves this map empty, so
        # route_cap answers the gateway's serial default of 1 and the factory keeps dispatching, throttled per
        # route, instead of stopping; load_route_caps records why for the once-only route.cap_unavailable notice.
        self.route_caps = {}
        self.route_caps_loaded = False
        self.route_caps_error = None
        self.route_cap_reported = False
        # Each value is the earliest monotonic time its route may next announce saturation - a due threshold,
        # which is why the gate compares now >= stored and stores now + ROUTE_SATURATED_SECONDS. So a saturated
        # route reports an episode rather than every poll it holds an item.
        self.route_noted = {}
        # The routes the last dispatch poll gated, as {alias: in_flight}. Status names them and the first
        # release on one clears the entry, so the key reports which route holds an item now rather than a
        # saturation the gate's minutes-long event window would keep reporting after the route has room again.
        self.route_saturated = {}
        try:
            _delivery, self.classifier_max = concurrency_limits(repo)
        except Exception:
            self.classifier_max = 1
        if self.pool_models:
            # A classification pool runs its allowed slots in parallel; a single slot stays serialized.
            self.classifier_max = max(self.classifier_max, len(self.pool_models))
        self.last_slot = None
        self.error = None
        self.draining = False
        self.idle = False
        self.ready_empty = None
        self.poll_at = 0
        # The deploy safe point's own cadence: every recurring duty keeps a timer beside poll_at.
        self.deploy_probe_at = 0
        # The wait after a failed deploy request, doubled per failure like defer_backoff.
        self.deploy_backoff = 0
        # Set once this controller records its own deploy intent, so a restart can tell its own
        # interrupted record from a fresh one left by a dead process (deploying-state-unrecoverable).
        self.deploy_recorded = False
        self.store_at = 0
        self.remediate_at = 0
        self.last_blocker = None
        self.awake_at = 0
        # The delivery cursor labels are reconciled at launch; a runtime requeue (or a crash) can put them out of
        # step with the recorded next_step again, so also reconcile on a slow timer during the run.
        self.cursor_at = 0
        self.decisions_at = 0
        self.reviews_at = 0
        self.pr_sync_at = 0
        self.awake = []
        self.force = False
        # The listener is served from a second thread (see serve()): a long advance() must not make a
        # read-only status request wait or time out. Only the worker and availability maps and the waiter
        # list cross threads, so a narrow lock guards those; draining/error/force are single assignments.
        self.lock = threading.Lock()
        self.waiters = []
        # Manual and event trigger requests accepted by serve_clients; advance()
        # drains them through the same idempotent fire path as scheduled kinds.
        # serve_clients records each one in the trigger state before it answers
        # `accepted`, so a restart replays whatever a termination left unfired.
        self.trigger_requests = pending_trigger_requests(repo)
        self.listener = None
        self.budget_at = 0.0          # when the cached provider budget must be read again
        self.budget_remaining = None  # OpenRouter remaining USD, or None when unreadable
        self.budget_previous = None   # (remaining_usd, monotonic_read_at) for the depletion rate
        self.budget_blocked = False
        self.budget_diverged = False
        # Per-model backoff for a refused (429) request: the wait doubles so a lingering request's single slot
        # is not hammered every minute. Reset when the model answers.
        self.defer_backoff = {}
        # The deadline alarm fires once per stall window; the gap latch keeps a disabled timeout from being
        # re-reported on every poll. last_progress_at is the newest claim or step start, in wall-clock seconds.
        self.deadline_alarmed = False
        self.deadline_gap_noted = False
        self.last_progress_at = time.time()

    def mutex(self):
        """The instance mutex, or a no-op context when a probe built this Controller through `__new__`.

        Guard and probe cases reach advance() and status() on a Controller that never ran __init__ (a
        `__new__` plus the few attributes that case needs), so `self.lock` there is an AttributeError that
        aborts the poll before it does anything. A launched controller owns its mutex and serializes exactly
        as before; the no-op only covers the shapes that never had a mutex to take.
        """
        lock = getattr(self, "lock", None)
        return lock if lock is not None else nullcontext()

    def status(self):
        # Only models currently deferred, with the seconds left before the controller retries them: an expired
        # deferral must not linger in the status as if it were still blocking that model.
        now = time.monotonic()
        with self.mutex():
            workers = list(self.workers.values())
            deferred = list(self.unavailable.items())
            route_saturated = dict(getattr(self, "route_saturated", None) or {})
        unavailable = {model: "%s (retry in %ds)" % (reason, max(0, int(until - now)))
                       for model, (until, reason) in deferred if until > now}
        triggers = self.trigger_status()
        self_deploy = _self_deploy_status(self.repo)
        try:
            from .quality import active_scan_status
            quality_scan = active_scan_status(self.repo)
        except Exception:  # noqa: BLE001 - status is printed even when optional scan state is unreadable
            quality_scan = None
        # `.get`, not `[]`: status is the report a caller reads on a controller built outside launch (a guard
        # or a probe hands it only the step-log dir), and a missing log key raised KeyError before the report
        # reached stdout. Both keys stay present in the documented shape; only an unset value reads None.
        return displayed_status(dict(
            pid=os.getpid(), state="draining" if self.draining else "unhealthy" if self.error else "running",
            log=self.env.get("SOFA_CONTROLLER_LOG"), step_logs=self.env.get("SOFA_STEP_LOG_DIR"),
            uptime_seconds=int(time.monotonic()-self.started), workflow_version=version(self.steps), error=self.error,
            active_steps=[w.info for w in workers],
            **({"unavailable_models": unavailable} if unavailable else {}),
            **({"route_saturated": route_saturated} if route_saturated else {}),
            **({"quality_scan": quality_scan} if quality_scan else {}),
            **({"triggers": triggers} if triggers else {}), self_deploy=self_deploy))

    def trigger_status(self):
        '''Read declared triggers and their persisted fire/pause state for status.'''
        try:
            from .project_config import load_workflow
            from .triggers import TriggersState, parse_triggers
            cfg, _template, _shared = load_workflow(self.repo)
            entries = ((cfg.get("scheduling") or {}).get("triggers") or [])
            parsed, _diagnostics = parse_triggers(entries)
            state = TriggersState(self.repo)
            rows = []
            for trigger in parsed:
                name = trigger.name or trigger.action or trigger.kind
                rows.append({
                    "name": name,
                    "last_fired": state.fired(name),
                    "next_due": None,
                    "paused": any(state.is_paused(process) for process in trigger.processes),
                })
            return rows
        except ERRORS as exc:
            # An unreadable trigger state must be distinguishable from "no
            # triggers configured": record it instead of reporting silence.
            activity("trigger.status_unavailable", reason=str(exc))
            return []

    def cancel(self):
        for worker in self.workers.values():
            worker.cancel()
        for keepalive in self.awake:
            keepalive.kill()
            keepalive.wait()
        self.awake = []

    def finish(self, worker, failure=None, *, forced=False, killed=False):
        info = worker.info
        name, iid = info["step"], info["issue"]
        planner = "queue" in self.steps[name]
        outcome = "step.failed" if failure else "step.completed"
        if failure:
            if planner:
                recovered = recover_planning_attempt(self.repo, self.env, self.steps, active=(iid, name),
                                                     reason=failure, forced=forced, step_log=info.get("step_log"))
                # Recovery returns None when there is nothing to project (the run is gone, or the item was
                # left unchanged); keep the worker's own failure outcome in that case instead of unpacking.
                if recovered is not None:
                    outcome, failure = recovered
            else:
                row = _store(self.repo).issue(iid)
                failed_issue(self.repo, self.env, row, name, failure, forced=forced)
        elif not planner:
            nxt = self.steps[name]["next"]
            _store(self.repo).update(iid, guard={"assignee": ACTOR, "status": "in_progress"},
                                     set={"assignee": None, "status": "open" if nxt else "closed"},
                                     remove=[PREFIX+name, *worker.retries],
                                     add=[PREFIX+nxt] if nxt else [])
        if not failure:
            # The model answered, so its slot is free and the next refusal starts a fresh backoff.
            with self.lock:
                self.defer_backoff.pop(info.get("model"), None)
        if outcome == "step.deferred":
            # A retryable provider/model failure (rate limit, timeout, output contract). The gateway is the
            # probe: back off and retry without charging the item a retry or holding it.
            if info.get("model"):
                self.defer_model(info["model"], failure)
            # A model-less step (e.g. the forge merge, deferred by a momentarily busy forge) has no model to
            # defer; it retries on the next claim. The generic step.deferred activity below records it. Do not
            # latch the controller unhealthy for it -- doing so paused dispatch for two minutes on a busy forge.
        elif outcome == "step.provider_fault":
            # Configuration/budget faults are not per-item failures: pause dispatch with an alarm at the
            # provider/controller level so every item stops hammering the same broken route or exhausted key.
            self.provider_fault(info.get("model"), failure)
        if planner:
            record(Path(info["step_log"]), outcome, reason=failure)
        activity(outcome, **info, reason=failure)
        with self.lock:
            del self.workers[iid]
        if info.get("model"):
            self.route_freed(info["model"], info)

    def ordered_steps(self):
        """The first eligible step receives the slot, in the configured map order.

        A planning workflow's served order is decided where the map is built, by the
        profile's `scheduling.planning_order` (src/sofa/project_planner.py ordered),
        so nothing is inferred here: an inference would silently disagree with the
        order the operator reads in the profile. Command workflows keep their
        configured order for the same reason."""
        return list(self.steps.items())

    def defer_model(self, model, reason):
        # The reset is read from the provider's original text; the labelled text is what the ledger, status and
        # activity carry, so every reader can name the model without re-parsing a prefixed reason.
        reset = reset_in_reason(reason)
        reason = deferral_reason(model, reason)
        ledger = Ledger(ledger_path(self.repo))
        if reset:
            # The provider reported its daily budget as spent: treat the remaining budget as zero until the reset.
            ledger.exhaust_model(model, reset, reason)
            seconds = max(60, reset - time.time())
        else:
            # The gateway is the busy probe: LiteLLM has no per-deployment busy query and does not queue, so a
            # refusal (429) is the only "busy" signal. Wait, then retry — and double the wait each time so a
            # lingering request's single slot is not hammered every minute (which burnt retries and tripped the
            # deferral cap while a long upstream call was still running). A success resets the backoff.
            with self.lock:
                seconds = min(DEFER_BACKOFF_CAP, max(60, self.defer_backoff.get(model, 0) * 2))
                self.defer_backoff[model] = seconds
        with self.lock:
            self.unavailable[model] = (time.monotonic()+seconds, reason)
        activity("model.deferred", model=model, reason=reason, retry_seconds=int(seconds))

    def provider_fault(self, model, reason):
        """Fail fast on a provider configuration/budget fault: pause dispatch and raise an alarm.

        A 401/403/404 route or credentials fault and a 402/exhausted budget are provider-level states:
        retrying every queued item against them multiplies the failure without generating any useful
        work. The item that hit it is released (no retry charged) and the ledger pauses until an operator
        fixes the provider and resumes, or until the reported reset time.
        """
        from .failure import PROVIDER_BUDGET, classify
        failure_class = classify(reason)
        ledger = Ledger(ledger_path(self.repo))
        try:
            if failure_class == PROVIDER_BUDGET:
                reset = reset_in_reason(reason)
                ledger.pause("provider budget-exhausted", reset)
                kind = "provider_budget"
            else:
                ledger.pause("provider configuration: " + str(reason)[:200], None)
                kind = "provider_configuration"
        except ERRORS as exc:
            activity("provider.pause_failed", model=model, reason=str(exc))
        provider = provider_for(model, self.repo)
        with self.lock:
            label = deferral_reason(model, str(reason)) if model else str(reason)
            self.unavailable[model or provider] = (time.monotonic() + DEFER_BACKOFF_CAP, label)
        activity("provider.fault", kind=kind, provider=provider, model=model, reason=reason,
                 no_retry_charged=True)
        activity("alarm.raised", kind=kind, provider=provider, model=model, reason=reason)

    def provider_budget(self):
        """The OpenRouter remaining credit, cached on a cadence predicted from the depletion rate.

        The provider is the hard ceiling on a key shared with other consumers; Sofa's own cap is the diwan
        pool. Closer to empty reads more often, so the ceiling is fresh when it is about to bind."""
        now = time.monotonic()
        if now < self.budget_at:
            return self.budget_remaining
        try:
            from .provider_budget import from_gateway, interval, remember
            budget = from_gateway()
            self.budget_remaining = budget["remaining_usd"]
            remember(self.repo, budget)
            seconds = interval(self.budget_remaining, self.budget_previous, now=now)
        except ERRORS as exc:
            # An unreadable budget must not stop the factory; the next step still fails loudly if the
            # provider really is out of credit.
            self.budget_remaining = None
            seconds = 60
            activity("budget.unavailable", error=str(exc))
        self.budget_previous = (self.budget_remaining, now)
        self.budget_at = now + seconds
        return self.budget_remaining

    def sofa_remaining(self):
        """USD Sofa's own cap still allows, or None when the ledger is unreadable."""
        try:
            return Ledger(ledger_path(self.repo)).remaining()[1]
        except (OSError, sqlite3.Error):
            return None

    def reconcile_budget(self, provider_remaining):
        """Name it when the shared provider credit, not Sofa's own cap, is the binding constraint. The two
        disagree by design — the key is shared and its usage counts other consumers — so the operator should
        see which ceiling is in force instead of a silent behaviour change."""
        sofa_remaining = self.sofa_remaining()
        diverged = (provider_remaining is not None and sofa_remaining is not None
                    and provider_remaining < sofa_remaining - 0.01)
        if diverged and not self.budget_diverged:
            activity("budget.diverged", provider_remaining_usd=provider_remaining,
                     sofa_remaining_usd=sofa_remaining)
        self.budget_diverged = diverged

    def enforce_daily_budgets(self):
        """Keep models with a spent daily free budget out of rotation until the UTC day rolls over."""
        ledger = Ledger(ledger_path(self.repo))
        now = time.time()
        for model in self.pool_models:
            spent = ledger.exhausted_until(model, now)
            limit = self.daily_requests.get(model)
            if spent is None and limit:
                midnight = next_utc_midnight(now)
                used = ledger.requests_since(model, midnight - 86400)
                if used >= limit:
                    text = (f"free daily budget used: {used} of {limit} requests today; resets "
                            + datetime.fromtimestamp(midnight, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
                    # Label before storing: the restart re-read hands this same text back through this
                    # method, and deferral_reason is idempotent, so the model is named exactly once. The
                    # "resets <ISO>Z" clause stays intact for reset_in_reason, so the reset window survives.
                    reason = deferral_reason(model, text)
                    ledger.exhaust_model(model, midnight, reason)
                    spent = midnight, reason
                    activity("model.budget_exhausted", model=model, used=used, limit=limit, reset_at=midnight)
            if spent:
                until = time.monotonic() + spent[0] - now
                with self.lock:
                    # A reason the ledger already carries a prefix for is stored unchanged: no second label.
                    self.unavailable[model] = (until, deferral_reason(model, spent[1]))

    def maybe_reconcile_cursors(self):
        """Self-heal delivery cursor drift on a slow timer.

        Launch reconciles once, but a runtime operator requeue or a crash can leave a label missing or
        disagreeing with the recorded next_step again; the controller then claims the wrong step and the worker
        refuses it as a lost claim until the item is held. The scan reads every open item, so pace it rather than
        run on the 2 s tick."""
        now = time.monotonic()
        if now < self.cursor_at:
            return
        self.cursor_at = now + CURSOR_RECONCILE_SECONDS
        if reconcile_cursors(self.repo, self.env, self.steps):
            activity("cursors.reconciled", reason="cursor labels realigned with recorded next_step")

    def maybe_sync_pull_request_states(self, store):
        """Refresh local PR open/closed state from the forge on a slow timer."""
        now = time.monotonic()
        if now < getattr(self, "pr_sync_at", 0):
            return
        self.pr_sync_at = now + 300
        try:
            from . import forge
            from .gateway import local_json
            from .project_config import state_dir
            op = json.loads((state_dir(self.repo) / "operator.json").read_text(encoding="utf-8"))
            token = forge.forge_token(op)
            def git(_repo, *args):
                return subprocess.check_output(
                    ["git", "-C", str(self.repo), *args], text=True,
                    stderr=subprocess.DEVNULL).strip()
            remote = forge.remote(git, self.repo)
            if not remote or not token:
                return
            api = forge.api_base(remote) + forge.pull_list_path(remote, "all")
            page_size = forge.pull_page_size(remote)
            rows = []
            for page in range(1, 21):
                data, _ = local_json(f"{api}&page={page}", forge.headers(remote, token), None, 30)
                batch = data if isinstance(data, list) else data.get("data", []) if isinstance(data, dict) else []
                rows.extend(batch)
                if len(batch) < page_size:
                    break
            live = {}
            for row in rows:
                if not isinstance(row, dict) or not isinstance(row.get("number"), int):
                    continue
                # GitHub's list response exposes merged_at rather than a merged boolean; a merged PR is
                # closed with merged_at set, and both forges report the individual merged/state shape.
                state = ("merged" if row.get("merged") or row.get("merged_at")
                         else str(row.get("state") or "open").lower())
                live[row["number"]] = state
            changed = 0
            for item in store.list(status="open"):
                sofa = (item.get("metadata") or {}).get("sofa") or {}
                impl = sofa.get("impl") if isinstance(sofa.get("impl"), dict) else {}
                pr = impl.get("pull_request") if isinstance(impl.get("pull_request"), dict) else None
                if not pr or not isinstance(pr.get("number"), int):
                    continue
                state = live.get(pr["number"])
                if state and str(pr.get("state") or "open").lower() != state:
                    pr["state"] = state
                    store.update(item["id"], metadata={"sofa": sofa})
                    changed += 1
            if changed:
                activity("pull_requests.synced", changed=changed)
        except Exception as exc:  # noqa: BLE001 - status refresh must never fault dispatch
            activity("pull_requests.sync_failed", error=f"{type(exc).__name__}: {exc}")

    def maybe_fire_scheduled_reviews(self, store, records=None):
        """Create due interval-triggered review items (monthly file-memory/candidate scans) once per window."""
        now = time.monotonic()
        if now < getattr(self, "reviews_at", 0):
            return
        self.reviews_at = now + 60
        try:
            from .improvements import fire_due_reviews
            from .profile import load_profile
            from .project_config import load_workflow
            _, template, _ = load_workflow(self.repo)
            # A non-mapping template is a malformed workflow, not a workflow with nothing to schedule: refuse it
            # by name here, ahead of the membership test, so the guard below logs review.schedule_failed instead
            # of returning early and silently disabling scheduled reviews. A Mapping that is not a dict keeps
            # its declared name, the same normalization project.declared_profile applies.
            if not isinstance(template, Mapping):
                raise ValueError("workflow document is not a mapping and declares no profile or planner")
            processes = template.get("processes") or []
            from .quality import QUALITY_PROCESS_ENTRY_STEPS
            quality_processes = [name for name in processes if name in QUALITY_PROCESS_ENTRY_STEPS]
            retrospective_processes = [name for name in processes
                                       if name in ("self-improvement", "retrospective-review")]
            if ("improvement-review" not in processes and not quality_processes
                    and not retrospective_processes):
                return
            # The declared name comes from profile_name, which delegates to profile.py's one resolver at call
            # time, so a test that patches sofa.profile.declared_profile_name sees this site consult the shared
            # rule. A template declaring neither `profile` nor `planner` is refused just below, so the silent
            # mvp default cannot fire a scheduled review under Chufu's bindings; the guard logs that refusal
            # as review.schedule_failed, so a broken workflow never pauses dispatch.
            name = profile_name(template)
            if not name:
                raise ValueError("workflow declares no profile or planner")
            profile, _versions = load_profile(name=name)
            revision = subprocess.check_output(
                ["git", "-C", str(self.repo), "rev-parse", "HEAD^{commit}"], text=True).strip()
            created = []
            if "improvement-review" in processes:
                created.extend(fire_due_reviews(store, self.repo, profile, revision))
            if quality_processes:
                from .quality import fire_due_heatmap_scans
                created.extend(fire_due_heatmap_scans(store, self.repo, profile, revision,
                                                      processes=quality_processes))
            if retrospective_processes:
                from .self_improvement import fire_due_retrospective_items
                created.extend(fire_due_retrospective_items(
                    store, self.repo, profile, revision, processes=retrospective_processes))
            if created:
                activity("review.scheduled", items=created)
        except Exception as exc:  # noqa: BLE001 - a scheduled review must never pause dispatch
            activity("review.schedule_failed", error=f"{type(exc).__name__}: {exc}")

    def maybe_tick_decisions(self):
        """Replay or expire waiting gate decisions on a slow timer.

        `decisions.tick` closes a gate whose waiter already carries a terminal decision (crash between the two
        persists) and expires gates past their deadline. The experiment loop and CLI call it, but the controller
        dispatches planning steps itself, so without this timer those gates wait forever. Paced because the
        store scan is full, not indexed.
        """
        now = time.monotonic()
        if now < self.decisions_at:
            return
        self.decisions_at = now + DECISIONS_TICK_SECONDS
        try:
            from .decisions import tick
            resolved = tick(_store(self.repo))
        except ERRORS as exc:
            # A transient store failure is a wait, not a controller fault: the pace was set above, so the next
            # due pass retries instead of the tick aborting dispatch for the whole controller.
            activity("decisions.tick_failed", reason=str(exc))
            return
        if resolved:
            activity("decisions.ticked", reason="replayed or expired waiting gates",
                     states=[d.get("state") for d in resolved])

    def pull_ready_edge(self, store=None, records=None):
        '''Fire one intake pull per empty episode of the ready-for-implementation queue.

        The ready_empty latch fires one pull per empty episode; each new episode
        (queue refilled and emptied again) mints the next durable edge id through
        TriggersState, and the pull_intake per-id idempotency remains the safety
        net for a crash-window replay. The edge sequence lives in the trigger
        state, not in this instance: a fire id excludes the clock, so a counter
        reset on restart would replay an edge whose item the store already holds
        and the refire would be skipped.

        An advance passes the store snapshot it already read so this check does not scan the store again.
        '''
        if not any(spec.get("queue") == "ready-for-implementation" for spec in self.steps.values()):
            return
        try:
            if records is not None:
                offers = store.ready_from(records, type="task", labels=["sofa:q-ready-for-implementation"])
            else:
                offers = _store(self.repo).ready(type="task", labels=["sofa:q-ready-for-implementation"])
        except ERRORS as exc:
            # An unreadable probe is not evidence the queue is non-empty: drop the
            # latch so the next good observation counts as a fresh empty edge.
            self.ready_empty = None
            activity("trigger.ready_query_failed", reason=str(exc))
            return
        if offers is None:
            self.ready_empty = None
            activity("trigger.ready_query_unknown", reason="ready() returned no result")
            return
        rows = offers if isinstance(offers, list) else offers.get("issues", [])
        if rows:
            self.ready_empty = False
            return
        if self.ready_empty:
            return
        from .triggers import TriggersState, pull_intake
        try:
            state = TriggersState(self.repo)
            edge = state.next_edge("ready-empty")
            state.record_edge("ready-empty", edge)
            # Persist the consumed edge before the write: a crash between the two
            # costs one pull the next tick re-issues under the next edge, instead
            # of replaying an occupied edge and losing the pull for good.
            state.save()
        except ERRORS as exc:
            activity("trigger.pull_state_failed", reason=str(exc))
            return
        try:
            pull_intake(_store(self.repo), str(self.repo), f"ready-empty-{edge}", time.time())
        except ERRORS as exc:
            # No item exists for that edge, so leave the episode un-fired and let
            # the next tick retry under the next unoccupied edge id.
            activity("trigger.pull_failed", reason=str(exc))
            return
        self.ready_empty = True

    def drain_trigger_requests(self, store):
        """Evaluate accepted manual/event requests through the shared fire path.

        serve_clients only queues the request and answers `accepted`; the fire
        must happen on the controller thread so a status request never waits on
        a Store write and a replayed caller key is idempotent (one item per key).
        """
        from .triggers import Trigger, enqueue_fire
        with self.lock:
            pending, self.trigger_requests = list(self.trigger_requests), []
        for index, action in enumerate(pending):
            request = trigger_request(action)
            if request is None:
                activity("trigger.request_refused", reason="invalid trigger request")
                continue
            try:
                enqueue_fire(store, str(self.repo), Trigger(kind=request["trigger"]), 0.0,
                             request["body"], key=request["key"])
                # The swap above already emptied the in-memory queue, so the
                # forget runs inside the same guard: a fault here must keep this
                # request and every unprocessed one queued exactly like a fire
                # fault, or an acknowledged trigger waits for a restart.
                self.forget_trigger_request(request["key"])
            except Refused as exc:
                # A genuine caller-key conflict is the caller's error: one item
                # already exists with a different body, so drop this request.
                activity("trigger.fire_failed", kind=request["trigger"], reason=str(exc))
                self.forget_trigger_request(request["key"])
            except ERRORS as exc:
                # The store failed before the fire landed. The client was already
                # told `accepted`, so keep this request and every unprocessed one
                # for the next tick instead of losing them.
                self.requeue_trigger_requests(pending, index)
                activity("trigger.drain_failed", kind=request["trigger"], reason=str(exc))
                return
            except BaseException:
                # An out-of-contract fault (a store defect, a bug) must not
                # withhold acknowledged work: keep this request and every
                # unprocessed one queued, then let the fault surface.
                self.requeue_trigger_requests(pending, index)
                activity("trigger.drain_unexpected", kind=request["trigger"])
                raise

    def requeue_trigger_requests(self, pending, index):
        """Put the faulting request and every unprocessed one back, under the lock.

        One definition for both fault branches, so a transient store failure and
        an out-of-contract fault withhold exactly the same set of requests.
        """
        with self.lock:
            self.trigger_requests = pending[index:] + self.trigger_requests

    def forget_trigger_request(self, key):
        """Delete a fired request's durable record; a failed delete only costs a replay.

        `ERRORS` already contains `Refused`; stating it here keeps the drain's
        `except Refused` branch meaning only the fire's caller-key conflict, so a
        corrupt-state refusal at the delete never drops the unprocessed suffix.
        """
        from .triggers import TriggersState
        try:
            TriggersState(self.repo).forget_request(key)
        except (Refused, *ERRORS) as exc:
            # The item exists already, so a failed delete costs one idempotent
            # replay after the next restart, never a second item.
            activity("trigger.request_forget_failed", key=key, reason=str(exc))

    def ledger_gate(self):
        """A paused (or otherwise blocked) ledger is a normal "stop dispatching" state, not a controller fault:
        clear a reconciled unreconciled-request pause, and otherwise skip claiming, so the controller resumes on
        its own when the pause lifts instead of latching until a relaunch."""
        try:
            ledger = Ledger(ledger_path(self.repo))
            if ledger.clear_reconciled_pause():
                activity("ledger.recovered", reason="reconciled unreconciled-request pause cleared")
            if ledger.paused_reason() == "unreconciled provider request":
                self.reconcile_orphaned_reservations(ledger)
            paused = ledger.paused_reason()
        except sqlite3.Error:
            return True  # an unreadable ledger is surfaced by health; do not wedge on it here
        if paused != self.last_blocker:
            self.last_blocker = paused
            if paused:
                activity("ledger.blocked", reason=paused, provider=provider_for(None, self.repo))
        return not paused

    def reconcile_orphaned_reservations(self, ledger):
        """Retire a reserved run whose request is unsettled and whose worker is gone.

        A step that dies between begin_request and settle leaves its run reserved with a pending request.
        Nothing retires it -- it is not the ledger's place, and a non-planner step's `finish` only releases the
        item -- and `clear_reconciled_pause` refuses while the request is pending, so a single dead delivery
        step wedges the whole factory until an operator retires the run by hand. A reserved run with no live
        worker is never legitimately in flight, so retire it (the request becomes `interrupted`) and clear the
        pause."""
        retired = False
        # One reader for both ledger shapes: `unsettled_reservations` returns the pin too, so no attribute
        # probe lets a stubbed or partly mocked ledger pick the code path the sweep runs.
        for run in ledger.unsettled_reservations():
            # `advance` keys the worker map by issue id; a caller may key it by run id. The pin's item and
            # family name the same worker, and a live run must never be retired out from under it.
            try:
                pin = json.loads(run.get("pin") or "{}")
            except (TypeError, ValueError):
                pin = {}
            if not isinstance(pin, dict):
                pin = {}
            member, family = pin.get("item"), pin.get("family")
            if (run["id"] in self.workers or run.get("item") in self.workers
                    or (isinstance(member, str) and member in self.workers)
                    or (isinstance(family, str) and family in self.workers)):
                continue
            try:
                ledger.retire_local_attempt(run["id"], "reserved run has no live worker")
            except (Refused, AttributeError, KeyError, TypeError) as exc:
                # A foreign or priced reservation is not this controller's to retire, and one malformed ledger
                # row must not abort dispatch: name the run and leave the pause for the operator instead of
                # swallowing either refusal.
                activity("ledger.blocked", reason=str(exc), run=run["id"], issue=run.get("item"))
                continue
            retired = True
            activity("step.reservation_reconciled", issue=run.get("item"), run=run["id"])
            # C9: freeing the ledger slot is not enough; a dead worker's Store claim must also be released
            # or the item is never offered again and no later delivery claim can admit it.
            self.release_orphaned_claim(run.get("item"))
        if retired:
            # Retiring the run's own request usually lifts the pause inside the ledger itself, so report the
            # recovery here: a sweep that cleared the pause must still log exactly one `ledger.recovered`.
            # A pause held by another live run's pending request is left alone.
            if ledger.paused_reason() is None or ledger.clear_reconciled_pause():
                activity("ledger.recovered", reason="retired a worker-less reservation")

    def release_orphaned_claim(self, item):
        """Hand a dead worker's item back to its queue after the sweep retired its run.

        A delivery worker that dies mid-request leaves the item `in_progress` under this controller's actor.
        Retiring the run frees the ledger slot but not the Store claim, so the item cannot be claimed again
        without an operator or a relaunch. Release it exactly the way launch does for an orphaned claim, and
        only when this actor still owns it: a foreign or already-released item is left untouched.
        """
        if not item:
            return False
        try:
            store = _store(self.repo)
            row = store.issue(item)
            if not hasattr(row, "get"):
                # A seam that answers in a shape nothing here can read is a failed release, not a no-op:
                # name it below instead of leaving the item claimed with no trace in the controller log.
                raise ValueError("unreadable issue record for " + str(item))
            if row.get("status") != "in_progress" or row.get("assignee") != ACTOR:
                return False
            note = "Orphaned controller step; inspect partial effects before retrying"
            current = row.get("notes") or ""
            store.update(
                item, guard={"assignee": ACTOR, "status": "in_progress", "notes": row.get("notes")},
                set={"assignee": None, "status": "open",
                     "notes": (current + "\n" + note).strip("\n") if current else note})
            # Verify the write against the stored state, not against whatever the update call returned: a store
            # refuses a stale compare-and-set by raising, by returning a marker, or by a silent no-op, and each
            # of those must reach issue.release_blocked instead of being logged as a release. A re-read needs
            # no contract on the update's return shape and is the same check the claim read above performs.
            after = store.issue(item)
            if not hasattr(after, "get"):
                raise ValueError("unreadable issue record after release for " + str(item))
            if after.get("status") == "in_progress" and after.get("assignee") == ACTOR:
                # A guarded update that still reports the claim held did not free the item, so the C9 promise
                # (offered again with no operator call) is unmet: name it instead of logging a release.
                raise ValueError("claim release did not take effect for " + str(item))
        except (*ERRORS, AttributeError, KeyError, TypeError) as exc:
            # No readable store here is not a reason to keep the factory paused: the run is already retired,
            # but name the failed release so the operator can find the item still claimed. A store seam that
            # answers in an unexpected shape lands here too, instead of aborting the sweep that frees the pool.
            activity("issue.release_blocked", issue=item, reason=str(exc), error_class=type(exc).__name__)
            return False
        activity("issue.released", issue=item, reason="reserved run retired; no live worker")
        return True

    def classifiers_running(self):
        """How many classification steps are in flight. The local classifier is single-slot, so extras only
        contend with the first and add roundtrip time the step's deadline does not have."""
        from .research import CLASSIFIERS
        return sum(1 for w in self.workers.values()
                   if self.steps.get(w.info["step"], {}).get("cursor") in CLASSIFIERS)

    def load_route_caps(self):
        """Read the catalogue's per-alias caps once, on the first pinned route the gate considers.

        Lazy because a Controller build answers status and tests far more often than it dispatches, and a slow
        or unreadable catalogue must not delay the instance claim serve() reports at launch. A catalogue that
        raises, or answers in a shape that is not a mapping, leaves the empty cap map and records why, so
        route_cap answers the gateway's serial default of 1 and no later poll re-reads the catalogue.
        """
        if getattr(self, "route_caps_loaded", False):
            return
        self.route_caps_loaded = True
        caps: object
        try:
            caps = route_caps(self.repo)
        except (*ERRORS, AttributeError) as exc:
            # A guard case drives advance() on a partly built Controller with no repo, and a catalogue seam that
            # answers in an unexpected shape is unreadable too: neither may abort dispatch, both take the
            # serial-cap default route_cap already applies to an empty map.
            self.route_caps_error = f"{type(exc).__name__}: {exc}"
            return
        if not isinstance(caps, dict):
            self.route_caps_error = f"unexpected catalogue caps: {type(caps).__name__}"
            return
        self.route_caps = caps

    def route_running(self, model):
        """How many in-flight workers are pinned to one model alias - the count the admission gate compares
        with route_cap. Counted per alias, not per provider: the contention this gate answers is on one gateway
        alias, and a provider-level count would throttle unrelated routes."""
        with self.lock:
            return sum(1 for worker in self.workers.values() if worker.info.get("model") == model)

    def route_cap(self, model):
        """The catalogue cap for one alias, never below 1: an unknown alias, a non-integer value and a
        non-positive one all fall back to the gateway's serial default of 1, so a bad catalogue entry throttles
        its route instead of blocking it forever."""
        caps = self.route_caps if isinstance(self.route_caps, dict) else {}
        try:
            return max(1, int(caps.get(model, 1)))
        except (TypeError, ValueError):
            return 1

    def route_freed(self, model, info):
        """Announce once that a gated route has room again.

        The gate reports an episode for ROUTE_SATURATED_SECONDS while a slot frees in seconds, so the status key
        alone would keep naming a route that holds nothing: the first release on a route this controller gated
        emits route.free and drops the entry, so the key disappears and a later saturation is a new transition.
        """
        # The map is captured under the lock, not before it: advance() clears the same object under this lock,
        # so a pop on a reference read outside it could name a route the current poll no longer gates.
        with self.mutex():
            saturated = getattr(self, "route_saturated", None)
            if not isinstance(saturated, dict) or saturated.pop(model, None) is None:
                return
        activity("route.free", model=model, step=info.get("step"), issue=info.get("issue"))

    def keep_alive(self):
        """No heartbeat: reclaim is event-driven, not time-based. Launch releases every orphaned claim (no
        owner can still be running), and a killed step releases its own claim in finish(). Nothing keeps a
        lease warm; the tracker's lease expiry is only a backstop for a crash that never relaunches."""
        self.awake_at = time.monotonic() + 20

    def tick(self, force=False):
        """One supervised advance. Returns a (event, error) transition to log, or None when the health is
        unchanged. A raised fault latches as unhealthy but is retried on the next tick and cleared by the
        first advance that succeeds, so a transient I/O error cannot stall the factory until a relaunch.
        Only a change of fault is reported, so a persistent one does not flood the log."""
        try:
            self.advance(force)
        except Exception as exc:  # noqa: BLE001 - any fault in a tick must be recorded, not kill the loop
            error = f"{type(exc).__name__}: {exc}"
            if error == self.error:
                return None
            self.error = error
            return ("controller.paused", error)
        if self.error:
            error, self.error = self.error, None
            return ("controller.recovered", error)
        return None

    def store_tick(self):
        """Save and push the Store on its own cadence without ever failing the controller."""
        now = time.monotonic()
        if now < self.store_at:
            return
        repo = self.repo
        try:
            settings = store_commit.settings(repo) or {}
            raw = settings.get("interval", STORE_TICK_SECONDS)
        except ERRORS as exc:
            self.store_at = now + STORE_TICK_SECONDS
            activity("store.settings_failed", error=str(exc))
            return
        # A malformed interval must land on the settings_failed path: int() raises TypeError, ValueError and
        # OverflowError, none of which the narrow ERRORS tuple catches, and an escaping fault would leave
        # store_at unreset, so the cadence re-fired on every 2 s poll (advance's catch-all only records
        # store.tick_failed). A non-finite interval such as float('inf') is exactly such a case.
        try:
            interval = max(STORE_TICK_SECONDS, int(raw))
        except (TypeError, ValueError, OverflowError):
            self.store_at = now + STORE_TICK_SECONDS
            activity("store.settings_failed", error=f"invalid interval: {raw!r}")
            return
        self.store_at = now + interval
        try:
            if not store_commit.due(repo, time.time(), max_files=settings.get("max_files", 100),
                                    max_minutes=settings.get("max_minutes", 60)):
                return
        except ERRORS as exc:
            activity("store.due_failed", error=str(exc))
            return
        try:
            store_commit.save(repo)
            reason = store_commit.sync(repo)
            if reason:
                activity("store.conflict" if "conflict" in reason.lower() else "store.push_deferred",
                         reason=reason)
                return
        except Refused as exc:
            reason = str(exc)
            if "conflict" in reason.lower():
                activity("store.conflict", reason=reason)
            else:
                activity("store.push_deferred", reason=reason)
        except ERRORS as exc:
            activity("store.failed", error=str(exc))
        else:
            activity("store.committed", repo=str(repo))

    def check_deadline(self, records=None):
        """Alarm once per stall window: runnable work waits and nothing was claimed or started in time.

        A stall is a wait, not a fault, so it is an event rather than a controller error. The window is
        `stall_timeout`; when it is null or absent both the stall and the deadline alarm are disabled, and the
        event names that gap instead of guessing a window. `queue.idle` keeps its own meaning.
        """
        from .operator import duration
        try:
            cfg, _template, _shared = load_workflow(self.repo)
            raw = cfg.get("stall_timeout")
            if raw is None:
                raw = (cfg.get("scheduling") or {}).get("stall_timeout")
            seconds = None if raw is None else duration(raw)
        except ERRORS:
            # An unreadable workflow is diagnostics' to report; never pass it off as a disabled timeout.
            self.deadline_alarmed = False
            return
        if seconds is None:
            self.deadline_alarmed = False
            if not self.deadline_gap_noted:
                self.deadline_gap_noted = True
                activity("alarm.disabled", kind="deadline", setting="stall_timeout",
                         reason="stall_timeout is null or absent; stall and deadline alarms are disabled")
            return
        self.deadline_gap_noted = False
        try:
            store = _store(self.repo)
            rows = store.records() if records is None else records
            waiting = bool(store.ready_from(rows, labels=["sofa:q-ready-for-implementation"], type="task"))
        except ERRORS:
            # An unreadable queue is not evidence of a stall: drop the latch so a good read alarms again.
            self.deadline_alarmed = False
            return
        if not waiting:
            self.deadline_alarmed = False
            return
        last = max([self.last_progress_at] + [w.info.get("started_at") or 0 for w in self.workers.values()])
        if time.time() - last < seconds:
            # Work moved inside the window: re-arm, so the next stall raises a second alarm.
            self.deadline_alarmed = False
            return
        if self.deadline_alarmed:
            return
        self.deadline_alarmed = True
        activity("alarm.raised", kind="deadline", stall_seconds=seconds, last_progress_at=last)

    def advance(self, force=False):
        for worker in list(self.workers.values()):
            name = worker.info["step"]
            killed = False
            if worker.process is not None and (rc := worker.process.poll()) is not None:
                failure = f"Sofa step {name} exited {rc}" if rc else None
                interrupted = False
            elif force or time.monotonic() >= worker.deadline:
                worker.cancel()
                failure = "Sofa step interrupted: " + ("forced shutdown" if force else "deadline exceeded")
                interrupted = force
                killed = True
            else:
                continue
            try:
                self.finish(worker, failure, forced=interrupted, killed=killed)
            except Exception as exc:
                # This child has exited; retain durable state for relaunch and keep supervising its peers.
                # A bug here must not kill the controller and orphan every in-flight claim and reservation.
                self.error = f"{type(exc).__name__}: {exc}"
                activity("controller.paused", error=self.error, active=worker.info)
                with self.lock:
                    del self.workers[worker.info["issue"]]
        if self.workers and time.monotonic() >= self.awake_at:
            self.keep_alive()
        probe_at = getattr(self, "deploy_probe_at", 0)
        if not self.draining and not self.workers and time.monotonic() >= probe_at:
            # The probe loads and validates the workflow and shells out to git, so it keeps the paced cadence
            # every other recurring duty in advance() has; unpaced, an idle controller paid that cost on each
            # poll wake and each unrelated event. The timer starts at 0, so the first idle tick probes at once.
            self.deploy_probe_at = time.monotonic() + DEPLOY_PROBE_SECONDS
            # C5 safe point: nothing is in flight, so a deploy can re-exec the
            # installed launcher without interrupting a step. Record the intent
            # before the request, so a crash between the two stays visible.
            try:
                settings = _deploy_entry("settings")
                pending = _deploy_entry("pending")
                read_state = _deploy_entry("read_state")
                write_state = _deploy_entry("write_state")
                head = _deploy_entry("head")
                # The acting collaborator is part of the gate. Resolving it later, inside request_deploy,
                # left a module that exposes the five probes but no request action passing this check: the
                # intent was recorded, the drain latched, and the deploy silently never happened.
                action = _deploy_request_action()
                if all((settings, pending, read_state, write_state, head)) and action is not None:
                    cfg, _template, _shared = load_workflow(self.repo)
                    threshold = settings(cfg)
                    recorded = read_state(self.repo) or {}
                    if not isinstance(recorded, dict):
                        recorded = {}
                    # A record left at "deploying" by an earlier controller means that deploy never
                    # completed: the process died between the record and the request, or the deploy side
                    # never finished it. Left alone, the gate below reads "deploying" and suppresses every
                    # later fire until an operator deletes deploy.json by hand (deploying-state-unrecoverable).
                    # The safe point always records a target, so a deploying record without one is another
                    # writer's state, not this one's interrupted intent, and is left untouched.
                    if (recorded.get("state") == "deploying" and recorded.get("target")
                            and not getattr(self, "deploy_recorded", False)):
                        stale = recorded.get("target")
                        write_state(self.repo, {**recorded, "state": "failed", "target": stale})
                        recorded = {**recorded, "state": "failed"}
                        try:
                            activity("deploy.stale_record_reconciled", target=stale)
                        except ERRORS:
                            pass
                    count = pending(self.repo)
                    if (threshold and isinstance(threshold, int) and isinstance(count, int)
                            and count >= threshold and recorded.get("state") != "deploying"):
                        target = head(self.repo)
                        # Carry the prior record forward: the installed revision is still the old one until
                        # the deploy completes, and status reads it from this same file.
                        write_state(self.repo, {**recorded, "state": "deploying", "target": target})
                        self.deploy_recorded = True
                        self.draining = True
                        try:
                            request_deploy(self.repo)
                            # The request went out: the next failure starts a fresh backoff.
                            self.deploy_backoff = 0
                        except ERRORS as exc:
                            # A request that did not go out must not stay recorded as deploying: the gate
                            # above suppresses every later fire on that word, so the deploy would never be
                            # asked again until an operator deleted deploy.json by hand.
                            # Recover first, record last, and guard the record: the activity write can fault
                            # on its own (a project whose log directory is gone - the same condition
                            # _self_deploy_status guards for), and an unguarded record ahead of the recovery
                            # skipped it, latching the drain and leaving the state at 'deploying' forever.
                            self.draining = False
                            # Pace a persistently failing request: the gate re-arms on "failed", so
                            # without this the fire -> refusal -> recover cycle repeats at the fixed probe
                            # cadence forever, rewriting deploy.json and the activity log each time
                            # (failed-request-retry-unbacked). Doubles and caps like defer_backoff.
                            previous = getattr(self, "deploy_backoff", 0)
                            self.deploy_backoff = min(DEFER_BACKOFF_CAP,
                                                      max(previous * 2, DEPLOY_PROBE_SECONDS * 2))
                            self.deploy_probe_at = time.monotonic() + self.deploy_backoff
                            try:
                                write_state(self.repo, {**recorded, "state": "failed", "target": target})
                            except ERRORS:
                                pass
                            try:
                                activity("deploy.request_failed", reason=str(exc), target=target)
                            except ERRORS:
                                pass
            except ERRORS as exc:
                # A faulting probe leg - an unreadable workflow, a settings/pending/head fault - must be
                # visible: the request-fault handler and the status probe both record theirs, and a bare
                # pass left every idle probe skipping with self-deploy never firing and nothing on record
                # (advance-probe-fault-unrecorded). Best effort: the record must not become a second fault.
                try:
                    activity("deploy.probe_failed", reason=str(exc))
                except ERRORS:
                    pass
        if self.draining or time.monotonic() < self.poll_at:
            return
        self.poll_at = time.monotonic() + 2
        # Every dispatch poll restates the saturation answer: a route this poll does not gate must not linger in
        # the report, so the map starts empty and only the admission gate below fills it. Cleared in place under
        # the same lock the gate fill and route_freed's pop take: rebinding the map unlocked gave the shared map
        # two mutation disciplines, and a reader that captured the old object could pop it after the swap.
        # `getattr`, not `[]`: a Controller built through `__new__` (a guard or a probe that never ran __init__)
        # reaches advance() in the suite, and the plain attribute raised AttributeError there before the poll
        # could run; an unset map is simply no saturation to restate.
        with self.mutex():
            saturated = getattr(self, "route_saturated", None)
            if isinstance(saturated, dict):
                saturated.clear()
        if time.monotonic() >= self.store_at:
            try:
                self.store_tick()
            except Exception as exc:  # noqa: BLE001 - a Store cadence fault must never escape advance
                activity("store.tick_failed", error=str(exc))
        remediate_at = getattr(self, "remediate_at", None)
        if remediate_at is not None and time.monotonic() >= remediate_at:
            self.remediate_at = time.monotonic() + REMEDIATE_INTERVAL_SECONDS
            try:
                from .remediation import triage_held, triage_parked
                actions = triage_parked(_store(self.repo), self.repo, limit=REMEDIATE_BATCH)
                actions += triage_held(_store(self.repo), self.repo, limit=REMEDIATE_BATCH)
                if actions:
                    activity("remediation.triaged", actions=actions)
            except Exception as exc:  # noqa: BLE001 - a parked sweep fault must never stop dispatching
                activity("remediation.failed", error=f"{type(exc).__name__}: {exc}")
        if self.pool_models:
            try:
                self.enforce_daily_budgets()
            except (OSError, sqlite3.Error) as exc:
                activity("model.budget_check_failed", error=str(exc))  # A 429 still defers the model.
        store = _store(self.repo)
        records = store.records()  # one full scan per advance, shared by the trigger check and every step
        wip_pull_requests = pull_request_backlog(records)
        try:
            # Store work happens only when something is queued. The gate reads without the lock; the drain
            # re-swaps under it, so an accept racing the gate is drained on the next tick and never lost.
            # Drains before the ledger gate and the provider-budget stop: an accepted request is never
            # withheld because dispatch is paused, so its recorded fire still lands on this tick. An
            # unreadable store is surfaced by health; accepted requests stay queued for the next tick.
            if getattr(self, "trigger_requests", None):
                self.drain_trigger_requests(store)
        except ERRORS as exc:
            activity("trigger.drain_failed", reason=str(exc))
        self.pull_ready_edge(store, records)
        self.maybe_fire_scheduled_reviews(store, records)
        self.maybe_sync_pull_request_states(store)
        self.maybe_tick_decisions()
        if not self.ledger_gate():
            return
        remaining = self.provider_budget()
        if remaining is not None and remaining <= 0:
            # The provider is the budget authority: stop dispatching rather than send into an exhausted key.
            if not self.budget_blocked:
                self.budget_blocked = True
                activity("budget.exhausted", provider="openrouter", remaining_usd=remaining)
            return
        self.budget_blocked = False
        self.reconcile_budget(remaining)
        self.maybe_reconcile_cursors()
        # CLASSIFIERS_SET is the set form of the same research.CLASSIFIERS vocabulary that classifiers_running
        # reads by membership; both name one cursor set, so a new classifier cursor reaches the slot count and
        # this gate's exemption together.
        from .research import CLASSIFIERS as CLASSIFIERS_SET
        # SOFA_MAX_WORKERS is the total in-flight limit from `concurrency()` (delivery + classifier). Classifiers
        # get their own budget inside it so delivery keeps its full per_project budget without the two being
        # double-counted (which let the controller hold per_project + classifier + classifier workers).
        delivery_cap = max(1, self.max_workers - self.classifier_max)
        for name, spec in self.ordered_steps():
            if self.draining or self.force or force:
                # A shutdown can arrive while this advance() is walking the steps. Return before claiming
                # another item; the next tick interrupts in-flight workers when force is set.
                return
            if wip_pull_requests and starts_new_work(name, spec):
                # Complete current work before starting new tasks: an actionable pull-request backlog
                # holds planning/intake/new-worktree steps while started tasks and reviews keep moving.
                continue
            if len(self.workers) >= self.max_workers:
                break
            classifiers = self.classifiers_running()
            if spec.get("cursor") in CLASSIFIERS_SET:
                # Classification runs its own slots in parallel and never consumes a delivery slot.
                if classifiers >= self.classifier_max:
                    continue
            elif len(self.workers) - classifiers >= delivery_cap:
                continue
            slots = spec.get("slots", [])
            # Only another classifier occupies a classifier model slot; a delivery worker on the same model
            # must not starve the reserved classification workers indefinitely.
            occupied = {w.info.get("model") for w in self.workers.values()
                        if str(w.info.get("step") or "").split(".")[-1] in CLASSIFIERS_SET}
            available = [s for s in slots if s not in occupied and
                         (s not in self.unavailable or self.unavailable[s][0] <= time.monotonic())]
            if self.last_slot in available and len(available) > 1:
                pos = slots.index(self.last_slot) + 1
                available = [s for s in slots[pos:]+slots[:pos] if s in available]
            if slots and not available:
                continue
            if not slots and self.unavailable.get(spec.get("model"), (0,))[0] > time.monotonic():
                continue
            labels, excluded, type_ = step_selector(self.steps, name)
            if not store.ready_from(records, labels=labels, exclude=excluded, type=type_):
                continue
            model = spec.get("model")
            # One predicate for both blocks below, so the outage report and the admission gate cannot drift apart.
            # A classifier cursor is exempt: the local classifier is a pinned local route, not a gateway alias,
            # and its concurrency is the profile's classifier slots counted above, so a catalogue cap must not
            # throttle it to the serial default and undo the dedicated classifier slot.
            pinned = bool(model) and spec.get("cursor") not in CLASSIFIERS_SET
            if pinned:
                # One read per launch, on the first pinned route: the gate below and the once-only outage
                # report both consume that map, so neither re-reads the catalogue while it holds an item.
                self.load_route_caps()
            # getattr defaults: guard cases build a Controller via __new__ without __init__, so keep the gate
            # from raising AttributeError there; __init__ sets all of them unconditionally, and load_route_caps
            # returns at once after the single read.
            if (pinned and getattr(self, "route_caps_error", None)
                    and not getattr(self, "route_cap_reported", False)):
                # The catalogue was unreadable at launch. Report that once, on the first pinned route the gate
                # considers, so an unrelated construction (the trigger replay test) records no controller event.
                self.route_cap_reported = True
                activity("route.cap_unavailable", error=self.route_caps_error)
            if pinned and (running := self.route_running(model)) >= self.route_cap(model):
                # The pinned route already runs at its catalogue cap. Leave the item unclaimed: claiming it would
                # start a worker that queues behind the cap, burns its deadline and fails as a TimeoutError
                # although nothing was generated. No claim, no step log, no worker, no deadline.
                cap = self.route_cap(model)
                # Recorded for status before the paced event below: the report is per poll, the log is once per
                # window, and an operator looking at an item that waits needs the per-poll answer. The map is
                # created on first use for the same `__new__`-built Controller the poll reset tolerates, so the
                # status key and the gate cannot disagree about whether the map exists.
                with self.mutex():
                    if not isinstance(getattr(self, "route_saturated", None), dict):
                        self.route_saturated = {}
                    self.route_saturated[model] = running
                windows = getattr(self, "route_noted", None)
                if windows is None:
                    windows = self.route_noted = {}
                noted_at = time.monotonic()
                if noted_at >= windows.get(model, 0):
                    # One event per route per window: a saturated route gates its item on every poll, and a
                    # per-poll event would bury the log this incident is diagnosed from.
                    windows[model] = noted_at + ROUTE_SATURATED_SECONDS
                    activity("route.saturated", step=name, model=model, cap=cap, running=running)
                continue
            if "queue" in spec and not spec.get("delivery"):
                # Planning steps are bound to the operator's planner inventory; a delivery step carries its own
                # pinned route (implementer or verifier) and is checked by ledger admission instead.
                from .project_planner import InventoryUnavailable, health
                from .research import RESEARCH_STEPS
                tried = []
                for slot in available if slots else [None]:
                    try:
                        model, paused, reservations, hold = health(self.repo, research=spec["cursor"] in RESEARCH_STEPS,
                                                                  slot=slot, step=spec["cursor"])
                    except InventoryUnavailable as exc:
                        # A transient gateway/inventory blip must not latch the controller unhealthy; defer the
                        # model and retry after a short wait, whether or not a classifier pool is configured.
                        tried.append((slot or spec.get("model") or "default", str(exc)))
                        self.defer_model(slot or spec["model"], str(exc))
                        continue
                    if blocker := paused or hold or (set(reservations) - self.workers.keys()):
                        # A blocked planning ledger is a wait, not a controller error: skip this poll and
                        # re-check, rather than latching the controller until a relaunch.
                        activity("ledger.blocked", reason=str(blocker), step=name)
                        return
                    self.unavailable.pop(model, None)
                    break
                else:
                    if tried:
                        # Every eligible model refused this poll. Keep each model's own 429 deferral, and name
                        # the whole exhausted inventory once so status and the step note show what was tried
                        # instead of one model the controller happens to be waiting on. No ledger entry and no
                        # status key is added: the approved aliases, the budget pause and the status shape stay
                        # untouched.
                        activity("models.exhausted", models=[model for model, _reason in tried],
                                 reason="every eligible model refused: " +
                                        "; ".join("%s: %s" % pair for pair in tried))
                    continue
            planner = "queue" in spec
            path = new_step_log(Path(self.env["SOFA_STEP_LOG_DIR"]), planner)
            issue = store.claim_ready_from(records, ACTOR, labels=labels, exclude=excluded, type=type_, step=name)
            if not issue:
                path.unlink()
                continue
            self.idle = False
            info = dict(step=name, issue=issue["id"], started_at=time.time(), step_log=str(path), model=model,
                        mechanism="model" if model else "compute")
            worker = Worker(info, time.monotonic() + spec["timeout_seconds"],
                            [l for l in issue.get("labels", []) if l.startswith(f"sofa:retry:{name}:")])
            with self.lock:
                self.workers[issue["id"]] = worker
            self.last_progress_at = max(self.last_progress_at, info["started_at"])
            activity("issue.claimed", **info, title=issue["title"])
            record(path, "issue.claimed", **info, title=issue["title"], workflow_version=version(self.steps),
                   skill=spec.get("skill"), skill_source=spec.get("skill_source"),
                   skill_version=spec.get("skill_version"))
            owner = os.getpid()
            def die_with_controller():
                # Linux PR_SET_PDEATHSIG. Also cover parent exit between fork and setting the signal.
                if ctypes.CDLL(None).prctl(1, signal.SIGKILL, 0, 0, 0) != 0 or os.getppid() != owner:
                    os._exit(125)
            try:
                argv = ([sys.executable, "-I", str(Path(sys.argv[0]).resolve()), "_plan", str(self.repo)]
                        if "queue" in spec else spec["command"])
                # The step is PID 1 of its namespace; run it under the reaper so orphaned grandchildren do not
                # accumulate as zombies for the step's whole life.
                argv = [sys.executable, "-I", str(Path(__file__).with_name("reaper.py")), "--", *argv]
                # A step's stdout/stderr (a planner worker's traceback included) belongs in its own step log,
                # not the controller's: the controller log stays a stream of JSON events.
                with path.open("ab") as output:
                    worker.process = subprocess.Popen([*NAMESPACE, *argv], cwd=self.repo,
                        env={**self.env, "SOFA_PROJECT_ROOT": str(self.repo), "SOFA_ISSUE_ID": issue["id"],
                             "SOFA_CLASSIFIER_SLOT": model if slots else "",
                             "SOFA_STEP": name, "SOFA_STEP_LOG": path.name, "SOFA_CONFIG_PIN": spec.get("stamp", ""),
                             # A spec value of None must not reach Popen's env: subprocess rejects a non-str
                             # value with a TypeError, which would fail an already-claimed step over a
                             # missing profile name instead of running it with an empty one.
                             "SOFA_DECLARED_PROFILE": spec.get("declared_profile") or "",
                             "SOFA_RESOLVED_PROFILE": spec.get("resolved_profile") or ""},
                        stdin=subprocess.DEVNULL, stdout=output, stderr=output, preexec_fn=die_with_controller)
                activity("step.started", **info, pid=worker.process.pid, timeout_seconds=spec["timeout_seconds"])
            except (OSError, subprocess.SubprocessError):
                self.finish(worker, "Sofa could not start this step; inspect the controller log")
                raise
            if slots:
                self.last_slot = model
            self.poll_at = 0  # Fill the remaining worker slots without waiting for this issue's completion.
            continue
        self.check_deadline(records)
        if not self.idle and not self.workers:
            activity("queue.idle", reason="no eligible issue")
            self.idle = True


def trigger_request(action):
    """Normalize a manual/event trigger control request, or None when malformed.

    The accepted kinds and the key/body shape have one definition, in
    `triggers.trigger_request`: this transport gate and the persistence gate
    that writes triggers.json cannot disagree about what a request is. Only the
    declared kind, the caller idempotency key and the body cross into the
    controller: nothing from a request builds a command or a path.
    """
    from .triggers import trigger_request as accepted
    return accepted(action)


def record_trigger_request(repo, request):
    """Persist one accepted request before the caller is told `accepted`.

    The fire runs later, on the controller thread, so this record is what makes
    the acknowledgment survive a termination or a store failure in between.
    """
    from .triggers import TriggersState
    TriggersState(repo).record_request(request)


def pending_trigger_requests(repo):
    """The accepted-but-unfired requests a restarted controller must replay.

    An unreadable trigger state is not fatal here: the next accepted request is
    refused with the same error, which is what surfaces the corruption.
    """
    from .triggers import TriggersState
    try:
        return TriggersState(repo).pending_requests()
    except (Refused, *ERRORS) as exc:
        # The replay queue is what makes an acknowledged request outlive the
        # process: an unreadable state file drops it, so name the loss at the
        # moment it happens instead of starting clean and silent.
        activity("trigger.state_unreadable", reason=str(exc))
        return []


def serve_clients(c, stop):
    """Read control requests while the main loop supervises workers. One advance() can block for the
    length of a bounded bd call, far longer than the client's status timeout, so answering status inline
    would report a live controller as unresponsive and hide an in-progress shutdown. A stop request sets
    the shared drain flags and hands the client to serve(), which replies once the workers have drained;
    a stop that arrives after draining began is answered with `shutdown in progress` instead."""
    while not stop.is_set():
        try:
            client, _ = c.listener.accept()
        except TimeoutError:
            continue
        except OSError:
            break
        try:
            client.settimeout(2)
            our_peer(client)
            with client.makefile("rb") as stream:
                action = message(stream)
            if isinstance(action, dict) and "trigger" in action:
                request = trigger_request(action)
                if request is None:
                    send(client, {"state": "refused",
                                  "reason": "trigger request needs manual or event, a key and a body"})
                    continue
                try:
                    # Recorded before the reply: `accepted` for a request only
                    # this process remembers is lost with the process.
                    record_trigger_request(c.repo, request)
                except Refused as exc:
                    # A fired caller key is spent, not a body conflict: name it so
                    # a retrying operator stops instead of minting a second item.
                    reason = ("trigger key already fired"
                              if "trigger key already fired" in str(exc)
                              else "could not record trigger request")
                    activity("trigger.request_record_failed", reason=str(exc))
                    send(client, {"state": "refused", "reason": reason})
                    continue
                except ERRORS as exc:
                    # A state write fails as OSError; a corrupt file is refused.
                    # Both answer refused, so neither kills the responder thread.
                    activity("trigger.request_record_failed", reason=str(exc))
                    send(client, {"state": "refused", "reason": "could not record trigger request"})
                    continue
                with c.lock:
                    c.trigger_requests.append(request)
                send(client, {"state": "accepted"})
                continue
            if isinstance(action, dict):
                if action.get("pid") != os.getpid():
                    send(client, {"state": "stopped", "reason": "original controller exited"})
                    continue
                watch = action.get("watch")
                action = action.get("stop")
            else:
                watch = False
            if action in ("shutdown", "force"):
                if c.draining and action != "force":
                    # A second graceful shutdown reports the state; a force stop is a deliberate
                    # escalation (Ctrl-C) and still interrupts the workers already draining.
                    send(client, {"state": SHUTDOWN_IN_PROGRESS})
                    continue
                c.force = c.force or action == "force"
                c.draining = True
                active = c.status()["active_steps"]
                activity("controller.draining", mode=action, active=active[0] if active else None,
                         active_steps=active)
                # Register before acknowledging: a drain that finishes between the two must still find and
                # notify this client, or it would wait for a "stopped" reply that never comes.
                with c.lock:
                    c.waiters.append(client)
                if watch:
                    send(client, {"state": "draining", "active_steps": active})
                client = None
            elif action == "status":
                send(client, c.status())
        except (ConnectionError, TimeoutError, PermissionError, ValueError):
            pass  # A denied or disconnected client cannot change controller ownership.
        finally:
            if client is not None:
                client.close()


def serve(repo, env, profile, notify, listener_fd):
    from . import instance
    with socket.socket(fileno=listener_fd) as listener:
        steps = workflow(profile, repo)
        if version(steps) != env["SOFA_LAUNCH_VERSION"]:
            raise ValueError("workflow changed during startup; rerun sofa launch")
        c = Controller(repo, env, steps)
        c.listener = listener
        def drain(*_):
            c.draining = True
        # signal.signal refuses to run off the main thread, and a serve driven by a test or an
        # embedding process must still reach its drain loop: only the main thread installs handlers.
        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGTERM, drain)
            signal.signal(signal.SIGINT, drain)
        listener.listen()
        listener.settimeout(0.2)
        activity("controller.started", pid=os.getpid(), workflow_version=version(steps))
        try:
            instance.claim(repo, address(repo))
        except (OSError, ValueError) as exc:
            activity("instance.claim_failed", error=str(exc))
        notify(c.status())
        # Read the provider's credits at startup instead of waiting for the first dispatch poll (which a
        # ledger gate can skip), so the dashboard and status have the provider budget as soon as Sofa starts.
        c.provider_budget()
        stop = threading.Event()
        responder = threading.Thread(target=serve_clients, args=(c, stop), daemon=True)
        responder.start()
        try:
            while True:
                force = c.force
                transition = c.tick(force)
                if transition:
                    event, error = transition
                    activity(event, error=error, active=c.status()["active_steps"])
                    if event == "controller.paused":
                        time.sleep(1)  # a persistent fault must not spin the loop
                if c.draining and not c.workers:
                    break
                time.sleep(0.1)  # Pace the poll loop now that accept() no longer does.
                try:
                    instance.refresh(repo, address(repo))
                except (OSError, ValueError) as exc:
                    activity("instance.refresh_failed", error=str(exc))
        finally:
            stop.set()
            responder.join(timeout=5)
            c.cancel()
            listener.close()
            try:
                instance.release(repo)
            except (OSError, ValueError) as exc:
                activity("instance.release_failed", error=str(exc))
            activity("controller.stopped", pid=os.getpid(), error=c.error)
            with c.lock:
                peers, c.waiters = list(c.waiters), []
            for peer in peers:
                try:
                    send(peer, {"state": "stopped", "error": c.error})
                except ConnectionError:
                    pass
                finally:
                    peer.close()
            # C6: the drain is complete and the project instance is released, so the deploy may
            # replace this process. It syncs origin main, installs and re-execs; a failure keeps
            # state=failed and logs deploy.failed, and this process exits without an exec so the
            # next launch retries the install.
            try:
                _deploy_module().run(repo, env)
            except Exception as exc:  # noqa: BLE001 - a failed deploy must not hide the shutdown
                # deploy.run already records deploy.failed with the target kept; this names the handoff
                # layer's own fault under a distinct event so one failure is not logged twice with the
                # second copy dropping the target (double-deploy-failed-event).
                activity("deploy.handoff_failed", reason=str(exc))


def start_controller(repo, env, listener, log, rollback, progress):
    r, w = os.pipe()
    with os.fdopen(r, "rb") as stream:
        try:
            proc = subprocess.Popen([sys.executable, "-I", str(Path(sys.argv[0]).resolve()),
                "_controller", str(repo), str(w), str(listener.fileno())], env=env, cwd="/",
                pass_fds=(w, listener.fileno()), start_new_session=True, stdin=subprocess.DEVNULL,
                stdout=log, stderr=log)
        finally:
            os.close(w)
        def stop_child():
            progress(f"Reaping the controller started by this launch (PID {proc.pid})")
            if proc.poll() is None:
                proc.kill()
            proc.wait()
        rollback.callback(stop_child)
        progress(f"Waiting for controller PID {proc.pid} to confirm readiness")
        if not select.select([stream], [], [], 180)[0]:
            raise ValueError("controller startup timed out")
        response = message(stream)
        if response.get("error") or response.get("state") != "running" or response.get("pid") != proc.pid:
            raise ValueError(response.get("error") or "controller did not confirm readiness")
        return response


def reconcile_at_launch(repo, progress):
    """Report the startup tracker sweep, and never let it abort the launch.

    Foreign writers are exposed by the recorded hashes, not prevented (issue-tracker design, foreign writes):
    every problem reconcile() returns becomes a progress line, and the parking stays inside the tracker. A
    raise is reported the same way. The sweep's own damage handling is not exhaustive - front matter that parses
    to a list raises AttributeError, a memory note with malformed YAML raises yaml.YAMLError, a state file that
    is not UTF-8 raises UnicodeDecodeError - so the whole call is guarded and a single damaged file never
    becomes a new abort path for launch.
    """
    try:
        problems = _store(repo).tracker.reconcile()
    except Exception as exc:  # noqa: BLE001 - the startup health report must never abort the launch
        progress(f"Reconcile: failed: {exc}")
        return
    for problem in problems:
        progress(f"Reconcile: {problem}")


def _recovery_failed(exc):
    """Record a recovered-deploy fault without letting the record become a second fault.

    Both recovery legs are best-effort ahead of start, and the activity write faults on its own when a
    project's log directory is gone: an unguarded record would escape the handler and abort the very
    launch the recovery exists to keep alive.
    """
    try:
        activity("deploy.recovery_failed", reason=str(exc))
    except ERRORS:
        pass


def recover_interrupted_deploy(repo, progress=lambda msg: None):
    """Reinstall the deploy intent a stopped process left unfinished, before start.

    A controller that recorded an intent and died before the deploy finished leaves deploy.json at
    deploying (failed, when the request or the install faulted) while the installed launcher still
    carries the old revision. The safe point then reads deploying and never fires again, so the next
    launch would keep starting a half-installed tree until an operator deleted the record by hand.
    The reinstall runs once, ahead of the controller, and only while the pending count still meets the
    profile's after_merges threshold; confirming is a separate leg after readiness, because installing
    is not proving the install. Returns the recovered record, or None when nothing needed recovery.
    """
    try:
        read_state = _deploy_entry("read_state")
        install = _deploy_entry("install")
        pending = _deploy_entry("pending")
        settings = _deploy_entry("settings")
        if not all((read_state, install, pending, settings)):
            return None
        recorded = read_state(repo) or {}
        if not isinstance(recorded, dict) or recorded.get("state") not in ("pending", "deploying", "failed"):
            return None
        cfg, _template, _shared = load_workflow(repo)
        threshold = settings(cfg)
        # 0 disables the feature; a non-int threshold is the profile's fault to report elsewhere.
        if not isinstance(threshold, int) or isinstance(threshold, bool) or threshold <= 0:
            return None
        count = pending(repo)
        if not isinstance(count, int) or isinstance(count, bool) or count < threshold:
            return None
        progress(f"Re-installing the recorded deploy target {recorded.get('target')}")
        install(repo)
        return recorded
    except ERRORS as exc:
        _recovery_failed(exc)
        return None


def confirm_recovered_deploy(repo, recorded, progress=lambda msg: None):
    """Confirm a recovered deploy only when the installed revision is its target.

    The record is the crash's evidence, not proof the install landed: a reinstall that left an older
    marker, or a target the launcher never reached, must stay pending so the next launch retries, and
    the deployed state (which is what resets the pending counter) is written on this confirmed leg alone.
    """
    if not recorded:
        return None
    try:
        installed = _deploy_entry("installed_revision")
        write_state = _deploy_entry("write_state")
        if installed is None or write_state is None:
            return None
        target = recorded.get("target")
        if not target or installed() != target:
            # An unconfirmed intent is recorded as "pending", never left at "deploying": the safe
            # point reads "deploying" as a deploy under way and would never fire again
            # (deploying-state-unrecoverable); the next launch's recovery leg retries "pending".
            if target:
                write_state(repo, {**recorded, "state": "pending", "target": target})
            progress("Deploy left pending: the installed revision does not match the recorded target")
            return None
        write_state(repo, {**recorded, "state": "deployed", "revision": target,
                           "deployed_revision": target})
        progress(f"Deploy confirmed at the installed revision {target}")
        return "deployed"
    except ERRORS as exc:
        _recovery_failed(exc)
        return None


def launch(repo, env, profile, step_logs, log, progress):
    import fcntl
    progress(f"Validating workflow, steps and approved bindings: {profile}")
    steps = workflow(profile, repo)
    config = state_dir(repo)
    logdir = repo/".sofa"/"logs"
    defaults = {"log": str(logdir/"controller.log"), "step_logs": str(logdir/"steps")}
    progress("Acquiring the launch lock and checking for an existing project controller")
    with (config/"launch.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        current = request(repo, "status")
        if blocked := blocked_state(current):
            raise ValueError(blocked)
        progress("Checking --controller-log and --step-logs destinations")
        logfile = log_path(defaults["log"] if log is None else log, "--controller-log")
        folder = log_path(defaults["step_logs"] if step_logs is None else step_logs, "--step-logs")
        if folder.is_relative_to(logfile):
            raise ValueError("--controller-log cannot also be the --step-logs directory or its parent")
        for dest in (logfile, folder):
            if (dest.is_relative_to(repo/".git")
                    or (dest.is_relative_to(repo/".sofa") and not dest.is_relative_to(logdir))):
                raise ValueError(f"use a log destination outside Git and the issue store: {dest}")
        if current and current["state"] == "running" and current["workflow_version"] == version(steps):
            if ((log is not None and str(logfile) != current.get("log", defaults["log"])) or
                    (step_logs is not None and str(folder) != current.get("step_logs", defaults["step_logs"]))):
                raise ValueError("controller is already running with different log paths; run sofa shutdown first")
            progress(f"Reusing healthy controller PID {current['pid']}; no services started")
            return dict(current, reused=True)
        progress(f"Checking writable transcript directory: {folder}")
        prepare_step_logs(folder)
        progress(f"Rotating any previous controller log and opening a new one: {logfile}")
        with controller_log(logfile) as output, socket.socket(socket.AF_UNIX) as listener:
            with redirect_stderr(output):
                startup_banner(env, version(steps))
            if current:
                progress(f"Draining existing controller PID {current['pid']} before replacement")
                request(repo, {"pid": current["pid"], "stop": "shutdown"})
            progress("Reserving the per-project controller socket")
            try:
                listener.bind(address(repo))
            except OSError as exc:
                if exc.errno == errno.EADDRINUSE:
                    raise ValueError("project socket is in use; check sofa status before relaunching") from exc
                raise
            logs = {"log": str(logfile), "step_logs": str(folder)}
            write_json(config/"last-logs.json", logs)
            try:
                with ExitStack() as rollback:
                    # sofa-78w.12 C9: launch opens the existing store the same read-only way (initialize=False),
                    # so the keepalive in advance() covers a store created before the route; the decision record
                    # and its pending persistence check sit in sofa/project.py beside the bd init line.
                    project_store(repo, env, initialize=False, progress=progress, rollback=rollback)
                    # The tracker sweep runs at startup, before anything snapshots the store: every foreign
                    # edit it cannot resolve is a progress line, and parking stays inside reconcile.
                    reconcile_at_launch(repo, progress)
                    progress("Checking for interrupted planner reservations and orphaned Store claims")
                    with redirect_stderr(output):
                        while recover_planning_attempt(repo, env, steps):
                            pass
                        # A forced stop can leave an unreconciled-request pause with nothing to reconcile.
                        ledger = Ledger(ledger_path(repo))
                        if ledger.clear_unreconciled_pause():
                            progress("Cleared a stale unreconciled-request pause from a previous stop")
                        paused = ledger.paused_reason()
                        if isinstance(paused, str) and paused.startswith("provider configuration:"):
                            # A provider outage/config fault pauses dispatch for operator repair. Once the
                            # operator fixes the gateway and relaunches, that stale pause must not block the
                            # repaired route forever; clear it so the controller can probe the route again.
                            ledger.resume(operator="sofa launch: cleared provider configuration pause after repair")
                            progress("Cleared stale provider configuration pause after gateway repair")
                        for row in _store(repo).list(status="in_progress", assignee=ACTOR):
                            note = "Orphaned controller step; inspect partial effects before retrying"
                            current = row.get("notes") or ""
                            _store(repo).update(row["id"], guard={"assignee": ACTOR, "status": "in_progress"},
                                                set={"assignee": None, "status": "open",
                                                     "notes": (current + "\n" + note).strip("\n") if current else note},
                                                add=[HOLD])
                        fixed = reconcile_cursors(repo, env, steps)
                        if fixed:
                            progress(f"Reconciled a stale step cursor on {fixed} work item(s)")
                        repaired = reconcile_decisions(repo)
                        if repaired:
                            progress(f"Reconciled {repaired} stale decision/gate pair(s)")
                    boot = diagnostics(repo, env, profile, None, prepared=steps, progress=progress)
                    for name, check in boot["health"].items():
                        if not check["ok"] and name not in ("interrupted_or_failed", "budget"):
                            raise ValueError(f"{name}: {check.get('error') or check}")
                    progress("Checking for an interrupted deploy to recover before start")
                    recovered = recover_interrupted_deploy(repo, progress)
                    progress("Testing worker user/PID namespaces with unshare")
                    try:
                        command(repo, env, *NAMESPACE, "/usr/bin/true")
                    except (OSError, subprocess.SubprocessError) as exc:
                        raise ValueError("worker namespace check failed; install unshare and enable unprivileged "
                                         f"user/PID namespaces in this container: {exc}") from exc
                    progress("Starting the project controller")
                    result = start_controller(repo, {**env, "SOFA_CONTROLLER_LOG": str(logfile),
                        "SOFA_STEP_LOG_DIR": str(folder), "SOFA_LAUNCH_VERSION": version(steps),
                        "SOFA_MAX_WORKERS": str(concurrency(repo))}, listener, output, rollback, progress)
                    progress(f"Controller PID {result['pid']} is ready")
                    confirm_recovered_deploy(repo, recovered, progress)
                    rollback.pop_all()
                    return result
            except ERRORS as exc:
                with redirect_stderr(output):
                    activity("controller.launch_failed", error=str(exc))
                raise ValueError(f"{exc}; inspect {logfile}") from exc


def lifecycle(action, repo, env, *, force=False, notify_fd=None, listener_fd=None, step_logs=None, log=None,
              progress=lambda msg: None):
    # Status runs on a project that may already be broken, and a caller may hand the repo over as a string:
    # an unnormalized path made the profile lookup a TypeError, so `sofa status` printed no JSON at all.
    # An omitted project is the current directory, not a TypeError before the report is assembled.
    repo = Path.cwd() if repo is None else Path(repo)
    profile = repo/".sofa/project.json"
    if action == "_controller":
        with os.fdopen(notify_fd, "w") as stream:
            def notify(data):
                stream.write(json.dumps(data) + "\n")
                stream.flush()
                stream.close()
            try:
                serve(repo, env, profile, notify, listener_fd)
            except ERRORS as exc:
                activity("controller.error", error=str(exc))
                if not stream.closed:
                    notify({"error": str(exc)})
                else:
                    print(f"controller exited: {exc}", file=sys.stderr, flush=True)
                return 1
        return 0
    if action == "launch":
        result = launch(repo, env, profile, step_logs, log, progress)
    elif action == "shutdown":
        current = request(repo, "status")
        if not force and (blocked := blocked_state(current)):
            raise ValueError(blocked)          # --force may escalate a drain that is already under way
        result = stop_controller(repo, current, force=force)
        if not force and (blocked := blocked_state(result)):
            raise ValueError(blocked)
    else:
        try:
            current = request(repo, "status")
        except (OSError, ValueError) as exc:
            current = dict(state="unresponsive", error=str(exc), active_steps=None, uptime_seconds=None)
        if current is None and launching(repo):
            raise ValueError("launch in progress")
        try:
            result = diagnostics(repo, env, profile, current)
        except Exception as exc:  # noqa: BLE001 - status answers one JSON report even when diagnostics faults
            # Status is the command an operator runs on a project that is already broken: a diagnostic
            # fault still leaves one JSON document naming it on stdout instead of an empty stdout.
            result = dict(current or {})
            result.setdefault("state", "unresponsive")
            result.setdefault("active_steps", [])
            result.setdefault("uptime_seconds", 0)
            result["project"], result["config"], result["error"] = str(repo), str(profile), str(exc)
            result["health"] = {"diagnostics": {"ok": False, "error": str(exc)}}
            # C4 is the documented shape of the status report, so the self_deploy block is present even when
            # diagnostics faulted: a reader must not have to tell a broken project from a missing key.
            result["self_deploy"] = _self_deploy_status(repo)
            try:
                from .dashboard_runtime import status as dashboard_status
                result["dashboard"] = dashboard_status(repo)
            except Exception:
                result["dashboard"] = {"state": "unknown", "pid": None, "port": None,
                                       "url": "", "error": "unavailable"}
    # default=str keeps exactly one JSON document on stdout when a probe leaves a non-JSON value (a Path, a
    # tuple of revisions) in the report: an operator reading a broken project needs the report, not a
    # traceback on stderr and an empty stdout.
    print(json.dumps(result, indent=2, default=str))
    return int(bool(result.get("error")) or any(not check["ok"] for check in result.get("health", {}).values()))
