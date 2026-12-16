"""Native manual gates, planner-validated task offers and the operator control surface."""

import argparse
import fcntl
import json
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from .storage import Store, StoreError
from diwan import Refused, encode
from .planning import criteria, derived, edges, need, persist, plannable, rows, text, utcnow, writer

# The entry step of each scheduled process: claimed by its queue label alone, never by a cursor, so an approved
# re-entry must not add `sofa:next-<step>` or the item becomes unclaimable (`ready` excludes cursors for a first
# step). Keep in step with the profiles' `first` flags (implement.worktree, internal-intake.separate-defects).
FIRST_STEPS = frozenset({"worktree", "separate-defects"})


class _LockDepth(threading.local):
    """Per-thread count of held decision locks, so a nested take re-enters instead of blocking on its own flock."""

    def __init__(self):
        self.depths: dict[str, int] = {}


_LOCK_DEPTH = _LockDepth()


@contextmanager
def _decision_lock(store):
    """Serialize every decision-record write made by ``decide``, ``tick`` or a close-time unwind.

    ``Store.close`` is reached both under ``writer(store)`` (planning closes a task there) and from callers
    holding nothing (promote, delivery, alarm, recovery), so the unwind cannot use the writer flock: ``flock`` is
    not re-entrant and the in-writer caller would block for ever. This is a second flock, on
    ``.sofa/decisions.lock``, which ``decide`` takes *after* the writer and the unwind takes alone -- no path holds
    it while waiting for the writer, so the two cannot deadlock -- and a read-modify-write of the waiter or gate
    record done by either is therefore never interleaved with the other, whatever lock state the caller holds.
    """
    key = str(Path(store.workspace) / ".sofa" / "decisions.lock")
    depths = _LOCK_DEPTH.depths
    if depths.get(key):
        depths[key] += 1
        try:
            yield
        finally:
            depths[key] -= 1
        return
    path = Path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = open(path, "a+", encoding="utf-8")
    try:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        depths[key] = 1
        try:
            yield
        finally:
            depths.pop(key, None)
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    finally:
        handle.close()


def open_decision(store, item, run, question, policy, queue, resume):
    owner = text(policy["owner"], "decision owner")
    title = "Sofa decision " + run + ": " + text(question, "question")[:140]
    matches = [g for g in store.gates_for(item["id"]) if g["title"] == title]
    need(len(matches) <= 1, "ambiguous native gate")
    gate = matches[0] if matches else store.manual_gate(item["id"], title)
    deadline = (datetime.fromisoformat(gate["created_at"].replace("Z", "+00:00"))
                + timedelta(seconds=policy["gate_seconds"])).isoformat()
    # Store.update JSON-merges metadata (RFC 7386): a key the fresh record omits survives from the item's
    # previous decision. A new waiting gate must not inherit the last gate's outcome, or it reads as answered
    # (observed: a review-escalation gate carried the earlier high-risk approval's `answer`/`at`). Explicit
    # None removes them.
    record = dict(id=gate["id"], run=run, owner=owner, question=question, deadline=deadline,
                  state="waiting", queue=queue, resume=resume, answer=None, actor=None, at=None)
    item["metadata"]["sofa"]["decision"] = record
    gate = store.issue(gate["id"])
    gate.setdefault("metadata", {})["sofa"] = dict(record, waiter=item["id"])
    persist(store, gate)


def release_task(store, task, run, policy, queue):
    m = task["metadata"]["sofa"]
    if m.get("released_by") == run:
        return
    a = m["assessment"]
    need(plannable(a) and m["origin_run"] == run, "invalid task release")
    m["released_by"] = run
    m["approval_required"] = (policy["risk"][a["change_risk"]]["human_gate"] == "required"
                              or policy["severity"].get(a["severity"], {}).get("human_gate") == "required")
    if m["approval_required"]:
        open_decision(store, task, run, "Approve " + a["change_risk"] + " risk for " + task["title"] +
                      "? Rollback: " + a["rollback"], policy, queue, "worktree")
        m["next_step"] = "human-gate"
        persist(store, task, add=["sofa:waiting"])
    else:
        persist(store, task, add=["sofa:q-" + queue])


def decide(store, waiter, gate_id, action, actor, answer, *, now=None):
    """Operator entry point, not an agent tool. Serialize expiry and manual decisions."""
    now = now or utcnow()
    need(now.utcoffset() is not None, "decision clock must be timezone-aware")
    with writer(store), _decision_lock(store):
        item = store.issue(waiter)
        m = item["metadata"]["sofa"]
        d = m["decision"]
        need(d["id"] == gate_id and action in ("approved", "denied", "expired"), "wrong gate or action")
        gate = store.issue(gate_id)
        need(gate["type"] == "gate" and (gate_id, "blocks") in edges(store, waiter),
             "missing native manual gate")
        if d["state"] == "waiting":
            need(gate["status"] == "open", "native gate closed outside the decision protocol; reconcile")
            overdue = now >= datetime.fromisoformat(d["deadline"])
            if overdue:
                action, actor, answer = "expired", "sofa-deadline", "Decision deadline elapsed"
            else:
                need(action != "expired" and actor == d["owner"], "only the named owner may decide before expiry")
            d.update(state=action, actor=actor, answer=text(answer, "decision answer"), at=now.isoformat())
            m.setdefault("decisions", []).append(dict(d))
            labels = ["sofa:waiting"]  # retained until the native gate close is also durable
            if action == "approved":
                m["next_step"] = d["resume"]
                # The answer must reach the resumed step, or a classification that gated on a code fact re-runs
                # blind and asks the same question again. The step prompt carries metadata.sofa.operator_answer.
                m["operator_answer"] = d["answer"]
                labels += ["sofa:q-" + d["queue"]]
                # A first step (worktree, separate-defects) is claimed by its queue alone and must carry no
                # cursor: adding one would make it unclaimable.
                if d["resume"] not in FIRST_STEPS:
                    labels.append("sofa:next-" + d["resume"])
            else:
                m.update(next_step="parked", park_reason=answer)
                labels.append("sofa:q-failed-work")
                if action == "expired":
                    m["notification"] = {"recipient": d["owner"], "gate": gate_id, "reason": answer, "at": d["at"]}
                    labels.append("sofa:notify")
            remove = ["sofa:step-pending"] if action == "approved" and d["resume"] == "separate-defects" else []
            persist(store, item, add=labels, remove=remove)
        else:
            need(action == d["state"] and actor == d["actor"] and answer == d["answer"],
                 "conflicting decision replay")
        gate.setdefault("metadata", {})["sofa"] = dict(d, waiter=waiter)
        if gate["status"] != "closed":
            persist(store, gate)
            # A gate is closed by its decision, not by re-printing the decision inside the operator's answer: a
            # reason that already leads with the state keeps just that ("approved: <answer>", never
            # "approved: Approved: ...").
            reason = d["answer"].strip()
            if not reason.lower().startswith(d["state"]):
                reason = d["state"] + ": " + reason
            store.resolve_gate(gate_id, reason)
        if "sofa:waiting" in store.issue(waiter).get("labels", []):
            store.update(waiter, remove=["sofa:waiting"])
        return d


TERMINAL_DECISION_STATES = ("approved", "denied", "expired", "superseded")


def _decision_recorded(history, decision):
    """True when the decision's terminal outcome already has its history entry, so a repair appends it once."""
    snapshot = {k: decision.get(k) for k in ("state", "actor", "answer", "at")}
    return any(isinstance(h, dict) and {k: h.get(k) for k in snapshot} == snapshot for h in history)


def supersede_decision(store, waiter, state="superseded", reason="", now=None):
    """Unwind a waiting decision when its waiter is closed, and repair a half-finished unwind.

    ``Store.close`` has no status parameter, so the close reason carries the terminal word. The body runs under
    ``_decision_lock`` -- the lock ``decide``/``tick`` take after the writer flock -- and never under the writer
    flock itself: flock is not re-entrant, and this function is reached from inside ``writer(store)`` (planning
    closes a task there) as well as from callers holding nothing (promote, delivery, alarm, recovery), so a writer
    flock taken here would block for ever on the first kind. Holding the decision lock means no concurrent
    ``decide`` can record an approval between this read and its write, so a close can never overwrite a decision
    made at the same moment. Every step is also idempotent, so a crash between the decision write, its history
    entry and the gate close is completed by the next call rather than left as a decision pair that cannot
    replay.
    """
    now = now or utcnow()
    need(now.utcoffset() is not None, "decision clock must be timezone-aware")
    with _decision_lock(store):
        item = store.issue(waiter)
        sofa = (item.get("metadata") or {}).get("sofa") or {}
        d = sofa.get("decision")
        if not isinstance(d, dict):
            return None
        history = [h for h in (sofa.get("decisions") or []) if isinstance(h, dict)]
        if d.get("state") == "waiting":
            d.update(state=state, actor="sofa-close", at=now.isoformat(),
                     answer=text(reason, "close reason") if reason else "closed")
            sofa["decisions"] = [*history, dict(d)]
            item.setdefault("metadata", {})["sofa"] = sofa
            persist(store, item, remove=["sofa:waiting"])
        elif d.get("state") not in TERMINAL_DECISION_STATES:
            return None
        elif not _decision_recorded(history, d):
            # A crash between the decision write and its history append leaves a terminal outcome with no record
            # of how it got there, so the pair cannot be read back; commit the outcome it already carries.
            sofa["decisions"] = [*history, dict(d)]
            item.setdefault("metadata", {})["sofa"] = sofa
            persist(store, item, remove=["sofa:waiting"])
        elif "sofa:waiting" in item.get("labels", []):
            # The crash stranded the label: a waiter carrying `sofa:waiting` is offered to the decision tick
            # again, so the repair clears it here, as one tracker update on one record like every other write in
            # this path.
            store.update(waiter, remove=["sofa:waiting"])
        gate = store.issue(d["id"])
        if gate.get("status") == "open":
            gate.setdefault("metadata", {})["sofa"] = dict(d, waiter=waiter)
            persist(store, gate)
            try:
                store.resolve_gate(d["id"], d["state"] + ": " + str(d.get("answer") or ""))
            except StoreError:
                # A concurrent close of the same gate won the race; read the status back instead of raising an
                # error the caller cannot act on, because the decision pair is whole either way.
                need(store.issue(d["id"]).get("status") == "closed", "gate close lost the race unresolved")
        return d


def _decidable(d):
    """The state of a decision block this sweep can act on, or ``None`` when the block was damaged.

    The sweep reads a gate ``id`` and, while the decision waits, a ``deadline``; replaying a terminal decision
    also needs the ``actor`` and ``answer`` that ``decide`` checks its replay against. A block missing any of
    them -- or one that is absent, not a mapping, or in a state no branch handles -- is damage from a partial
    unwind or a hand edit, and ``_repair_damaged_decision`` takes it below instead of a ``KeyError`` aborting
    every other waiter in the sweep.
    """
    if not isinstance(d, dict) or not isinstance(d.get("id"), str):
        return None
    state = d.get("state")
    if state == "waiting":
        # ``isinstance`` alone accepts a deadline that cannot be parsed or that carries no zone. The sweep's
        # ``now`` is timezone-aware, so ``now >= datetime.fromisoformat(...)`` would raise out of the whole
        # tick and abandon every other waiter. An unreadable deadline is damage like any other, so it takes
        # the same repair path as a missing one.
        try:
            deadline = datetime.fromisoformat(d["deadline"])
        except (KeyError, TypeError, ValueError):
            return None
        return state if deadline.utcoffset() is not None else None
    if state == "superseded":
        return state
    if state in TERMINAL_DECISION_STATES and isinstance(d.get("actor"), str) and isinstance(d.get("answer"), str):
        return state
    return None


def _repair_damaged_decision(store, item, *, past_gate):
    """Settle a ``sofa:waiting`` item whose decision block cannot be decided.

    The gate id lived only in the lost record, so an open native gate is found through the waiter's own
    ``blocks`` edge: left open it keeps the waiter out of ``store.ready`` while dropping the label removes the
    only marker that offered the item to a repair, which would strand it for good. A waiter that is still open
    and still at ``human-gate`` is not repaired at all -- a record may be restored and the question answered --
    so its gate and label stay. The write runs under the decision lock, like every other record write in this
    sweep, and takes no writer flock, so it cannot deadlock against ``decide``'s writer-then-decision order.
    """
    if not past_gate and item["status"] != "closed":
        return []
    with _decision_lock(store):
        gates = [g for g in store.gates_for(item["id"]) if g.get("status") == "open"]
        for gate in gates:
            store.resolve_gate(gate["id"], "superseded: decision record damaged")
        if "sofa:waiting" in store.issue(item["id"]).get("labels", []):
            store.update(item["id"], remove=["sofa:waiting"])
    # Reported like every other repair in this sweep: the label drop would otherwise be a silent mutation.
    return [{"id": item["id"], "state": "superseded", "gates": [g["id"] for g in gates]}]


def tick(store, now=None):
    """Expire overdue decisions and repair a waiting decision whose waiter stopped waiting.

    ``Store.close`` is reached from paths that do not unwind a decision (promote, delivery, alarm, recovery), and a
    waiter whose ``next_step`` moved on keeps its decision and native gate open; either way the item is stranded -
    closed with a live question, or blocked out of its own queue (observed on gate sofa-b43yuuxybpohyte5).
    ``refill`` calls this every cycle, so the tick is the boot repair: supersede the stale decision, close the gate
    and drop the label, without asking the operator or raising an expiry notification. A waiter still sitting at
    ``human-gate`` inside its deadline is a real open question and is left alone.
    """
    now = now or utcnow()
    results = []
    # ``rows`` leaves ``status`` as ``None`` (planning.rows) and the store reads that as "every status": this
    # single scan already returns a closed waiter a close path left with a live decision, so the closed repair
    # needs no second query.
    for item in rows(store, "--label", "sofa:waiting"):
        sofa = (item.get("metadata") or {}).get("sofa") or {}
        d = sofa.get("decision")
        state = _decidable(d)
        # One definition of "the waiter stopped waiting", shared by the damaged repair and the last branch: an
        # explicit move past the gate. A record that never wrote ``next_step`` (an older item, a fixture built
        # before the gate step) is still a gate question, and its own deadline decides it.
        past_gate = sofa.get("next_step") not in (None, "human-gate")
        if state is None:
            results.extend(_repair_damaged_decision(store, item, past_gate=past_gate))
        elif item["status"] == "closed":
            # A close path that did not unwind (promote, delivery, alarm, recovery) leaves the question live on a
            # closed item, and nobody can answer a closed waiter: supersede it here rather than ask. The unwind is
            # idempotent, so a waiter ``Store.close`` already unwound costs one read and no write.
            results.append(supersede_decision(store, item["id"], reason="waiter closed", now=now))
        elif state == "superseded":
            # ``decide`` replays only approved, denied or expired; the superseded terminal belongs to
            # ``supersede_decision``, which also finishes its history entry and its gate close. Reported by the
            # waiter's own id -- the shape ``_repair_damaged_decision`` reports -- so one sweep's results name the
            # items it repaired instead of each item's gate, whose id lives only in the decision block.
            supersede_decision(store, item["id"], reason="waiter left human-gate", now=now)
            results.append({"id": item["id"], "state": state, "gates": [d["id"]]})
        elif state != "waiting":
            # A decision already made but not yet published -- the answer written, the native gate still open --
            # is completed by replaying it through ``decide``.
            results.append(decide(store, item["id"], d["id"], state, d.get("actor"), d.get("answer"), now=now))
        elif now >= datetime.fromisoformat(d["deadline"]):
            # The deadline keeps its place ahead of the ``next_step`` repair: an overdue question still expires
            # with its notification, whatever else the waiter's record says.
            results.append(decide(store, item["id"], d["id"], "expired", "sofa-deadline",
                                  "Decision deadline elapsed", now=now))
        elif past_gate:
            results.append(supersede_decision(store, item["id"], reason="waiter left human-gate", now=now))
    return results


def validate_task(store, task, *, resume=False):
    m = task.get("metadata", {}).get("sofa", {})
    need(task["issue_type"] == "task" and not m.get("untrusted") and m.get("schema_version") == 1
         and (resume or m.get("next_step") == "worktree") and m.get("origin_run")
         and m.get("released_by") == m["origin_run"] and m.get("pool") == "chufu",
         "task is not a released Chufu plan")
    need(plannable(m["assessment"]) and type(m.get("approval_required")) is bool, "task lacks release policy")
    if m["approval_required"] or "decision" in m:
        d = m.get("decision") or {}
        need(d.get("state") == "approved" and d["actor"] == d["owner"]
             and (d["id"], "blocks") in edges(store, task["id"])
             and store.issue(d["id"])["status"] == "closed", "task lacks a resolved approval")
    parent = store.issue(m["parent"])["metadata"]["sofa"]
    diagnostic = m["work_class"] == "operations"
    need(task["id"] in parent.get("diagnostics" if diagnostic else "planned_tasks", [])
         and parent["source"]["revision"] == m["base"], "task not in parent plan")
    required = {tuple(e) for e in m["required_links"]}
    need((m["parent"], "discovered-from" if diagnostic else "parent-child") in required
         and required <= edges(store, task["id"]), "required task links missing")
    sensors = [store.issue(i)["metadata"]["sofa"]["criterion"] for i, k in required if k == "validates"]
    need(criteria(sensors) == criteria(m["done_criteria"]), "task criteria do not match linked sensors")
    if not diagnostic:
        t, = [t for t in parent["plan"] if derived(m["parent"], "task", t["key"]) == task["id"]]
        need(all((derived(m["parent"], "task", d), "blocks") in required for d in t["depends_on"])
             and m["assessment"] == parent["assessment"], "task diverged from classified plan")
        defined = criteria(parent["done_criteria"])
        need({c["id"] for c in sensors} == set(t["criteria"]) and all(defined.get(c["id"]) == c for c in sensors),
             "criteria differ from issue definition")


def offers(store, actor=None):
    """Return valid native-ready tasks or explicitly identify upstream work, decisions and blockers."""
    if actor is not None:
        text(actor, "actor")
    with writer(store):
        ready, blocked = [], []
        queues = ("rework", "operations", "ready-for-implementation")
        for q in queues:
            label = "sofa:q-" + q
            native = store.ready(labels=[label], exclude=["sofa:waiting"])
            for task in native:
                try:
                    validate_task(store, task, resume=q == "rework")
                    if q == "rework":
                        m = task["metadata"]["sofa"]
                        need(task["priority"] == 0 and m.get("next_step") == "implement" and
                             m.get("delivery", {}).get("route") == "rework", "not a candidate rework cursor")
                except (Refused, KeyError, TypeError, ValueError) as exc:
                    blocked.append({"item": task["id"], "reason": str(exc)})
                else:
                    ready.append(task)
            ids = {task["id"] for task in native}
            for item in rows(store, "--label", label):
                if item["id"] not in ids:
                    blocked.append({"item": item["id"], "reason": item.get("assignee") or
                                    sorted(i for i, k in edges(store, item["id"]) if k == "blocks" and
                                           store.issue(i)["status"] != "closed") or item["status"]})
        ready.sort(key=lambda t: (t["priority"], t["created_at"], t["id"]))
        if actor and ready:
            tid = ready[0]["id"]
            q, = [q for q in queues if "sofa:q-" + q in ready[0]["labels"]]
            claimed = store.claim_ready(actor, labels=["sofa:task-" + tid, "sofa:q-" + q],
                                        exclude=["sofa:waiting"], type="task")
            if claimed and claimed["id"] != tid:
                store.release(claimed["id"], actor)
                raise Refused("ready task changed during claim")
            need(claimed, "task no longer ready during claim")
            return {"action": "claimed", "item": tid}
        for item in rows(store, "--label-any", "sofa:waiting,sofa:q-failed-work"):
            m = item["metadata"]["sofa"]
            blocked.append({"item": item["id"], "reason": m.get("park_reason") or m.get("decision")})
        upstream = []
        for q in ("internal-issues", "internal-defects", "unreproducible-defects",
                  "internal-enhancements", "refactoring", "ktlo"):
            items = rows(store, "--label", "sofa:q-" + q)
            if not items:
                continue
            available = {r["id"] for r in store.ready(labels=["sofa:q-" + q])}
            for item in items:
                m = item["metadata"]["sofa"]
                if item["id"] not in available:
                    blocked.append({"item": item["id"], "reason": item.get("assignee") or
                                    sorted(i for i, k in edges(store, item["id"]) if k == "blocks") or item["status"]})
                    continue
                upstream.append({"item": item["id"], "queue": q, "step": m.get("next_step") or "separate-defects",
                                 "priority": item["priority"], "created": item["created_at"]})
        upstream.sort(key=lambda r: (r["priority"], r["created"], r["item"]))
        return {"action": "offer" if ready else "intake" if upstream else "blocked" if blocked else "empty",
                "tasks": [t["id"] for t in ready], "upstream": upstream, "blockers": blocked}


def freeze_planner(settings, capacity, *, owner):
    from .runner import freeze
    from .profile import load_profile
    from .planning import PLANNING_PROCESSES
    text(owner, "decision owner")
    p, _ = load_profile()
    return {proc["in"]: {step: freeze(settings, capacity, process=proc["name"], step=step, gate_owner=owner)
                         for step in map(str.strip, proc["graph"].split("->"))}
            for proc in p["processes"] if proc["name"] in PLANNING_PROCESSES}


def adopt_pending(ledger, store, policy):
    """Recover a cursor produced before the planner was enabled. Never re-run classification."""
    with writer(store):
        for item in rows(store, "--label", "sofa:q-internal-issues", "--label", "sofa:step-pending"):
            m = item["metadata"]["sofa"]
            step = m["next_step"]
            if step == "dedupe" and "sofa:next-dedupe" not in item["labels"]:
                persist(store, item, add=["sofa:next-dedupe"])
            elif step == "human-gate" and not m.get("decision"):
                with ledger.transaction() as db:
                    r = db.execute("SELECT id,output FROM runs WHERE item=? AND trace=? AND state='done'",
                                   (item["id"], m["step_runs"][-1])).fetchone()
                need(r is not None, "missing settled category result for gate")
                open_decision(store, item, r["id"], json.loads(r["output"])["handover"]["next"], policy,
                              "internal-issues", "separate-defects")
                persist(store, item, add=["sofa:waiting"], remove=["sofa:q-internal-issues", "sofa:next-human-gate"])


def recover_projections(ledger, store, traces):
    """A store outage after settlement must not strand the bead or cause another inference."""
    from .planning import park_failed
    from .runner import publish
    with ledger.transaction() as db:
        publishing = db.execute("SELECT id FROM runs WHERE state='publishing' AND "
                                "json_extract(pin,'$.delivery') IS NULL").fetchall()
    for row in publishing:
        publish(ledger, store, traces, row["id"])
    for item in rows(store, "--status", "in_progress"):
        actor = item.get("assignee") or ""
        if not actor.startswith("sofa-"):
            continue
        run = actor.removeprefix("sofa-")
        with ledger.transaction() as db:
            row = db.execute("SELECT pin,report FROM runs WHERE id=? AND item=? AND state='failed' "
                             "AND NOT EXISTS(SELECT 1 FROM requests WHERE run=? AND state='pending')",
                             (run, item["id"], run)).fetchone()
        if row and (pin := json.loads(row["pin"])).get("policy"):
            park_failed(store, pin, actor, run, row["report"])


def refill(ledger, store, traces, gateway, bundles, *, select_routes, defer_steps=(), **options):
    """Run one metered upstream step only when there is no eligible implementation task."""
    from .runner import dispatch
    recover_projections(ledger, store, traces)
    adopt_pending(ledger, store, bundles["internal-issues"]["separate-defects"]["policy"])
    tick(store)
    status = offers(store)
    if status["action"] != "intake":
        return status
    for u in status["upstream"]:
        step, q = u["step"], u["queue"]
        if step in defer_steps:
            continue
        if not store.step_ready(q, **({"step": step} if step != "separate-defects" else {})):
            continue
        bundle = bundles[q][step]
        run = dispatch(ledger, store, traces, gateway, bundle, routes=select_routes(bundle), **options)
        return {"action": "intake", "run": run, "step": step}
    return {**status, "action": "blocked"}


def classification_report(store, profile, sort_by, displays=None):
    from .profile import classification_label
    displays = displays or {}
    ranks = profile["classification"]["report_ranks"]
    need(sort_by in ranks, "unknown report sort field")
    result = []
    for item in rows(store, "--all"):
        m = item.get("metadata", {}).get("sofa", {})
        if "assessment" not in m:
            continue
        keys = {**m["assessment"], "work_class": m["work_class"]}
        labels = {f: classification_label(profile, f, keys[f], displays.get(f, {}).get(keys[f],
                  keys[f].replace("-", " ").capitalize())) for f in ranks}
        result.append({"item": item["id"], "labels": labels, "basis": keys["basis"]})
    return sorted(result, key=lambda r: (int(r["labels"][sort_by].split("-", 1)[0]), r["item"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for opt in ("workspace", "endpoint", "token-file"):
        parser.add_argument("--" + opt, required=True)
    subs = parser.add_subparsers(dest="cmd", required=True)
    for cmd in ("status", "tick", "report"):
        s = subs.add_parser(cmd)
        if cmd == "report":
            s.add_argument("--sort", default="priority")
    subs.add_parser("claim").add_argument("--actor", required=True)
    s = subs.add_parser("decide")
    for k in ("item", "gate", "actor", "answer"):
        s.add_argument("--" + k, required=True)
    s.add_argument("action", choices=["approved", "denied"])
    a = parser.parse_args()
    store = Store(a.endpoint, a.token_file, a.workspace)
    if a.cmd == "tick":
        result = tick(store)
    elif a.cmd == "decide":
        result = decide(store, a.item, a.gate, a.action, a.actor, a.answer)
    elif a.cmd == "report":
        from .profile import load_profile
        result = classification_report(store, load_profile()[0], a.sort)
    else:
        result = offers(store, getattr(a, "actor", None))
    print(encode(result))


if __name__ == "__main__":
    main()
