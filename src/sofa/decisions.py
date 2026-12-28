"""Native manual gates, planner-validated task offers and the operator control surface."""

import argparse
import fcntl
import json
import re
import threading
from contextlib import contextmanager
from datetime import datetime, timedelta
from pathlib import Path

from .storage import Store, StoreError
from diwan import Refused, encode
from .planning import (criteria, cursor_labels, derived, edges, need, persist, plannable, rows, text,
                       utcnow, writer)

# The entry step of each scheduled process: claimed by its queue label alone, never by a cursor, so an approved
# re-entry must not add `sofa:next-<step>` or the item becomes unclaimable (`ready` excludes cursors for a first
# step). Keep in step with the profiles' `first` flags (implement.worktree, internal-intake.separate-defects).
FIRST_STEPS = frozenset({"worktree", "separate-defects"})

# A gate question is free text. Classify it at open time so an operator sees at a glance how many
# human gates asked a person to read code: a citation of `path:line` is a source-inspection question,
# a genuine scope question is `scope`, anything else is `other`. The kinds are the only spelling a
# reader compares, so they live here beside the constructor.
QUESTION_KINDS = ("scope", "source-inspection", "other")
# `path/to/file.py:12`, optionally a range: a citation a person is asked to read, which is work the
# classifier's own research tools can do. Kept deliberately narrow so prose like "approve: yes" is not
# a citation.
_CITED = re.compile(r"[A-Za-z0-9_./-]+\.[A-Za-z0-9]+:\d+(?:-\d+)?")
_SCOPE = re.compile(r"\bscope\b|out[- ]of[- ]scope|in[- ]scope|scope[- ]check", re.IGNORECASE)


def classify_question(question):
    """The gate kind and cited paths for one free-text question.

    One reading of the question used by every gate write: a source citation makes the gate a
    source-inspection gate (the classifier asked a person to read code), an explicit scope word makes
    it a scope question, and anything else is other. The cited paths are returned without the line
    suffix so a report can name the code the gate pointed at.
    """
    text(str(question or ""), "question")
    cited = sorted({match.split(":", 1)[0] for match in _CITED.findall(str(question or ""))})
    if cited:
        return "source-inspection", cited
    if _SCOPE.search(str(question or "")):
        return "scope", []
    return "other", []

# A gate question is free text. Classify it at open time so an operator sees at a glance how many
# human gates asked a person to read code: a citation of `path:line` is a source-inspection question,
# a genuine scope question is `scope`, anything else is `other`. The kinds are the only spelling a
# reader compares, so they live here beside the constructor.
QUESTION_KINDS = ("scope", "source-inspection", "other")
# `path/to/file.py:12`, optionally a range: a citation a person is asked to read, which is work the
# classifier's own research tools can do. Kept deliberately narrow so prose like "approve: yes" is not
# a citation.
_CITED = re.compile(r"[A-Za-z0-9_./-]+\.[A-Za-z0-9]+:\d+(?:-\d+)?")
_SCOPE = re.compile(r"\bscope\b|out[- ]of[- ]scope|in[- ]scope|scope[- ]check", re.IGNORECASE)


def classify_question(question):
    """The gate kind and cited paths for one free-text question.

    One reading of the question used by every gate write: a source citation makes the gate a
    source-inspection gate (the classifier asked a person to read code), an explicit scope word makes
    it a scope question, and anything else is other. The cited paths are returned without the line
    suffix so a report can name the code the gate pointed at.
    """
    text(str(question or ""), "question")
    cited = sorted({match.split(":", 1)[0] for match in _CITED.findall(str(question or ""))})
    if cited:
        return "source-inspection", cited
    if _SCOPE.search(str(question or "")):
        return "scope", []
    return "other", []


def _deadline(d):
    """Parse a stored decision deadline, refusing an offset-less or unparseable stamp by name.

    ``datetime.fromisoformat`` accepts a stamp that carries no UTC offset, and comparing that naive value with
    the aware clock raises a bare TypeError out of the overdue check, so the refusal names the gate and the
    stored value instead. No naive-to-UTC coercion: a coerced stamp would hide the corrupt record, and a
    caller cannot act on a bare TypeError.
    """
    stamp = d.get("deadline")
    try:
        parsed = datetime.fromisoformat(stamp)
    except (TypeError, ValueError):
        raise Refused("decision gate " + str(d.get("id")) + " deadline is not a timestamp: "
                      + str(stamp)) from None
    need(parsed.tzinfo is not None and parsed.utcoffset() is not None,
         "decision gate " + str(d.get("id")) + " deadline is not a timezone-aware timestamp: " + str(stamp))
    return parsed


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


GATE_DETAIL_TEXT_FIELDS = ("problem", "decision", "consequences")
GATE_OPTION_FIELDS = ("label", "answer", "consequence")


def validate_gate_details(details):
    """Validate and normalize the operator-facing problem/decision/consequences payload.

    A gate that asks a person must present the situation, the exact decision, its consequences and either
    concrete multiple-choice options or an explanation of why the answer has to be open text. The record
    stores these fields beside the legacy ``question`` so old gates still render while new gates explain
    themselves without requiring the operator to reverse-engineer referee metadata.
    """
    need(isinstance(details, dict), "gate details must be an object")
    allowed = {*GATE_DETAIL_TEXT_FIELDS, "options", "alternatives"}
    unknown = sorted(set(details) - allowed)
    need(not unknown, "gate details has unknown field(s): " + ", ".join(unknown))
    clean = {key: text(details.get(key), "gate " + key).strip()[:2000]
             for key in GATE_DETAIL_TEXT_FIELDS}
    raw_options = details.get("options", [])
    need(isinstance(raw_options, list), "gate options must be an array")
    options = []
    for index, raw in enumerate(raw_options):
        need(isinstance(raw, dict), f"gate option {index} must be an object")
        extra = sorted(set(raw) - set(GATE_OPTION_FIELDS))
        need(not extra, f"gate option {index} has unknown field(s): " + ", ".join(extra))
        options.append({
            "label": text(raw.get("label"), f"gate option {index} label").strip()[:300],
            "answer": text(raw.get("answer"), f"gate option {index} answer").strip()[:2000],
            "consequence": text(raw.get("consequence"), f"gate option {index} consequence").strip()[:1000],
        })
    alternatives = details.get("alternatives", "")
    need(isinstance(alternatives, str), "gate alternatives must be text")
    alternatives = alternatives.strip()[:2000]
    need(bool(options) or bool(alternatives),
         "gate details must provide options or explain why there are no alternatives")
    clean["options"] = options
    clean["alternatives"] = alternatives
    return clean


def _gate_detail_fields(details):
    """All detail keys with explicit None when absent, so a reopened gate drops its predecessor's fields."""
    fields = {key: None for key in (*GATE_DETAIL_TEXT_FIELDS, "options", "alternatives")}
    if details is not None:
        fields.update(validate_gate_details(details))
    return fields


def open_decision(store, item, run, question, policy, queue, resume, *, deadline=None,
                  remind_at=None, escalate_to=None, step="unknown", details=None):
    """Open, or re-open, the native gate that carries a waiting decision.

    The only native-gate constructor: runner.dispatch and controller dispatch consume an approved decision
    instead of building a second gate, so an answered question is never asked again. tests/sofa/test_gates.py
    pins both halves of that rule.

    The computed deadline runs from the gate row's own ``created_at``, as it always has: a fresh gate gets
    the full configured window even when the item behind it is old, which a second decision on a long-lived
    item depends on. A caller that already holds a deadline passes it in and the computed one is not used.
    ``remind_at`` and ``escalate_to`` are optional: absent, the gate behaves exactly as before, expiring and
    parking at the computed deadline with the same notification record. Every supplied value is validated
    here, at the write, so an unreadable or zone-less stamp, or an escalation target that is not a name,
    refuses by name now instead of aborting a later tick pass for every other waiting gate.
    """
    if remind_at is not None:
        remind_at = _stamp(remind_at).isoformat()
    if escalate_to is not None:
        escalate_to = text(escalate_to, "escalation target")
    owner = text(policy["owner"], "decision owner")
    title = "Sofa decision " + run + ": " + text(question, "question")[:140]
    matches = [g for g in store.gates_for(item["id"]) if g["title"] == title]
    need(len(matches) <= 1, "ambiguous native gate")
    gate = matches[0] if matches else store.manual_gate(item["id"], title)
    if gate.get("status") != "open":
        # A task can hit the same gate title again after an earlier answer (for example a repeated guard-repair
        # no-progress gate). Reusing the closed gate leaves a waiting decision attached to a closed prerequisite,
        # so decide() refuses with "native gate closed outside the decision protocol". Reopen the native gate
        # before writing the fresh waiting record.
        if hasattr(store, "tracker"):
            store.tracker.reopen(gate["id"])
            gate = store.issue(gate["id"])
        else:
            gate = {**gate, "status": "open"}
    if deadline is None:
        # The gate row's own stamp, not the waiter's: an item older than the window would otherwise open a gate
        # whose deadline has already passed, and a second decision on a long-lived item would get no window at
        # all. A caller that already holds a deadline still passes it in and the computed one is not used.
        deadline = (_stamp(gate["created_at"]) + timedelta(seconds=policy["gate_seconds"])).isoformat()
    else:
        # A value that can never be honored is refused here, at the write, so it cannot sit persisted and abort
        # every later tick pass for the other waiting gates.
        deadline = _stamp(deadline).isoformat()
    # Store.update JSON-merges metadata (RFC 7386): a key the fresh record omits survives from the item's
    # previous decision. A new waiting gate must not inherit the last gate's outcome, or it reads as answered
    # (observed: a review-escalation gate carried the earlier high-risk approval's `answer`/`at`). Explicit
    # None removes them.
    # remind_at, escalate_to and escalated_at ride on the same record as the decision they schedule; the
    # store's merge patch drops an explicit None, so an unset field is absent exactly like the old record.
    question_kind, cited = classify_question(question)
    # The step that opened the gate rides the record beside the question and its kind, so the report
    # counts gates per step without parsing the question. An older caller that predates the keyword
    # keeps the documented `unknown` default, so a legacy record still counts.
    record = dict(id=gate["id"], run=run, owner=owner, question=question,
                  question_kind=question_kind, cited=cited, step=step, deadline=deadline,
                  remind_at=remind_at, escalate_to=escalate_to, escalated_at=None,
                  design_revision_limit=policy.get("design_revision_limit"),
                  **_gate_detail_fields(details),
                  state="waiting", queue=queue, resume=resume, answer=None, actor=None, at=None)
    item["metadata"]["sofa"]["decision"] = record
    # The reminder marker sits beside the decision record, so a re-opened gate on the same item would inherit
    # it and skip its own due reminder. Explicit None drops the stale key through the same merge patch that
    # removes the previous outcome above.
    item["metadata"]["sofa"]["reminder"] = None
    gate = store.issue(gate["id"])
    gate.setdefault("metadata", {})["sofa"] = dict(record, waiter=item["id"])
    persist(store, gate)


def risk_approval_request(task, m):
    """The referee brief for a release-time risk approval.

    High/extreme risk and critical severity route through the independent referee first instead of opening
    a human gate directly. The referee sees the task's assessment, design, criteria and rollback and either
    approves proceeding (allow_exception), sends a focused retry, or parks only a genuine operator decision.
    """
    a = m.get("assessment") or {}
    question = ("Approve " + str(a.get("change_risk") or "unknown") + " risk for "
                + str(task.get("title") or "") + "? Rollback: " + str(a.get("rollback") or "none"))
    return {"kind": "risk_approval", "reason": question[:1500], "resume": "worktree"}


def route_risk_approval(store, task, queue="ready-for-implementation", *, remove=()):
    """Queue a task for the referee risk review instead of asking the operator."""
    m = task["metadata"]["sofa"]
    request = risk_approval_request(task, m)
    from .implement import REFEREE_HISTORY, referee_question
    impl = m.get("impl")
    if not isinstance(impl, dict):
        impl = m["impl"] = {}
    question = referee_question(request)
    asked = [q for q in (impl.get("referee_questions") or []) if isinstance(q, str)]
    if question not in asked:
        asked.append(question)
    rounds = int(impl.get("referee_rounds") or 0) + 1
    impl.update(referee_rounds=rounds, referee_questions=asked[-REFEREE_HISTORY:],
                referee_request=dict(request, round=rounds))
    m["next_step"] = "referee"
    labels = set(task.get("labels") or [])
    clear = ({"sofa:waiting", "sofa:step-pending", *cursor_labels(task), *remove}) & labels
    persist(store, task, add=["sofa:q-" + queue, "sofa:next-referee"], remove=sorted(clear))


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
        route_risk_approval(store, task, queue)
    else:
        persist(store, task, add=["sofa:q-" + queue])


def route_risk_approvals(store):
    """Move legacy waiting release-risk gates to the referee route and close their native gates.

    Before risk approvals went through the referee, release opened a native gate whose question always reads
    "Approve <risk> risk for <title>? Rollback: ...", queued ready-for-implementation and resumed worktree.
    Keep those unanswered gates out of the operator's inbox by superseding the decision (recorded in history)
    and queueing the same task for the independent referee.
    """
    moved = []
    for item in rows(store, "--label", "sofa:waiting"):
        if item.get("status") != "open":
            continue
        sofa = (item.get("metadata") or {}).get("sofa") or {}
        d = sofa.get("decision") if isinstance(sofa.get("decision"), dict) else {}
        question = str(d.get("question") or "")
        if not (sofa.get("approval_required") is True and sofa.get("next_step") == "human-gate"
                and d.get("state") == "waiting" and d.get("queue") == "ready-for-implementation"
                and d.get("resume") == "worktree" and question.startswith("Approve ")
                and " risk for " in question and "? Rollback: " in question):
            continue
        gate_id = d.get("id")
        supersede_decision(store, item["id"], state="superseded",
                           reason="routed to referee risk review")
        fresh = store.issue(item["id"])
        m = fresh["metadata"]["sofa"]
        m["decision"] = None
        route_risk_approval(store, fresh, "ready-for-implementation", remove=["sofa:waiting"])
        moved.append({"id": item["id"], "state": "referee",
                      "gates": [gate_id] if gate_id else []})
    return moved


def _revisit(d):
    """The step a gate's ``revisit`` names, or None for a gate that never asked for one.

    A gate opened before the revise action carries no ``revisit``, so it keeps refusing ``revise`` as a
    wrong action instead of resuming somewhere arbitrary. The name becomes a ``sofa:next-`` label, so a
    value that is not a plain lower-case step name refuses by name: an unvalidated label built from
    stored text can steer the runner to a step the operator never chose.
    """
    value = d.get("revisit")
    if value is None:
        return None
    name = text(value, "revisit step")
    need(len(name) <= 64 and name.isascii() and name[:1].islower()
         and all(c.islower() or c.isdigit() or c == "-" for c in name),
         "revisit step is not a step name")
    return name


def _revisions(m):
    """Design revisions already spent on this item; a missing or damaged count reads as none.

    The runner may rewrite ``design_revisions`` with its step-to-digest planning input, so the
    spent count is mirrored in ``design_revision_count``; reading that first keeps the cap binding
    across a runner write between two revises.
    """
    value = m.get("design_revision_count")
    if type(value) is int and value >= 0:
        return value
    value = m.get("design_revisions")
    return value if type(value) is int and value >= 0 else 0


def _revision_limit(m, d):
    """The resolved operator.design_revision_limit for this gate, or None when no cap is configured.

    The cap arrives either on the decision record or on the waiter's metadata, so both are read before
    deciding none was configured. A value that is present and not a positive integer refuses by name
    rather than silently lifting the cap, because a mistyped cap would re-run design for ever.
    """
    for source in (d, m):
        value = source.get("design_revision_limit")
        if value is None:
            continue
        need(type(value) is int and value > 0, "invalid design revision limit")
        return value
    return None


def decide(store, waiter, gate_id, action, actor, answer, *, now=None):
    """Operator entry point, not an agent tool. Serialize expiry and manual decisions."""
    now = now or utcnow()
    need(now.utcoffset() is not None, "decision clock must be timezone-aware")
    with writer(store), _decision_lock(store):
        item = store.issue(waiter)
        m = item["metadata"]["sofa"]
        d = m["decision"]
        need(d["id"] == gate_id, "wrong gate or action")
        # A gate carrying `revisit` accepts "revise" on top of the original three actions; an old waiting
        # gate without it keeps refusing "revise" as a wrong action, so it cannot be sent back to re-run
        # work it never asked to re-run.
        revisit = _revisit(d) if action == "revise" else None
        need(action in ("approved", "denied", "expired") or revisit, "wrong gate or action")
        gate = store.issue(gate_id)
        need(gate["type"] == "gate" and (gate_id, "blocks") in edges(store, waiter),
             "missing native manual gate")
        if d["state"] == "waiting":
            need(gate["status"] == "open", "native gate closed outside the decision protocol; reconcile")
            overdue = now >= _deadline(d)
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
                # A resumed waiter is not parked any more, so the deny/expiry marker must not outlive it:
                # reconcile_prs closes the pull request behind a parked waiter, and a stale marker would
                # comment on and close the pull request whose gate the operator just re-approved. Explicit
                # None drops the key through the store's merge patch, so a waiter that never parked keeps it
                # absent, and the stale park_reason goes with it.
                m["pr_reconcile"] = None
                m["park_reason"] = None
                if d["resume"] == "merge" and d["queue"] == "pull-request":
                    # An operator-approved review gate authorizes merging this pull request; later conflict
                    # resolution or re-review must not re-ask the same decision.
                    m["operator_merge_approved"] = True
                labels += ["sofa:q-" + d["queue"]]
                # A first step (worktree, separate-defects) is claimed by its queue alone and must carry no
                # cursor: adding one would make it unclaimable.
                if d["resume"] not in FIRST_STEPS:
                    labels.append("sofa:next-" + d["resume"])
            elif action == "revise":
                step = revisit or ""
                need(step, "revise needs a revisit step")
                limit = _revision_limit(m, d)
                if limit is not None and _revisions(m) >= limit:
                    # At the cap the item parks instead of re-running design: a design that comes back
                    # unanswered after the configured revisions is work an operator must see, and one
                    # more revision would spend the same budget on the same loop.
                    m.update(next_step="parked",
                             park_reason=f"design revision limit {limit} reached: {d['answer']}")
                    labels.append("sofa:q-failed-work")
                else:
                    m["next_step"] = step
                    # The answer must reach the re-run design step, exactly as it reaches a resumed step
                    # after an approval; without it the design asks the operator the same question again.
                    m["operator_answer"] = d["answer"]
                    revisions = _revisions(m) + 1
                    m["design_revision_count"] = revisions
                    m["design_revisions"] = revisions
                    labels.append("sofa:q-" + d["queue"])
                    if step not in FIRST_STEPS:
                        labels.append("sofa:next-" + step)
            else:
                m.update(next_step="parked", park_reason=answer)
                # A denied or expired gate parks the waiter; the pull request behind it, if any, is
                # commented and closed by the `sofa reconcile-prs` sweep (project.reconcile_prs), never
                # here. `decide` holds no forge handle, and importing `promote` to reach one would cycle
                # back through promote's own module-level import of this module, so it records the intent.
                m["pr_reconcile"] = "pending"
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
        from .activity import activity
        activity("decision.superseded", waiter=waiter, gate=d["id"], state=d.get("state"),
                 reason=d.get("answer"))
        return d


def _repaired(store, item, gate_id, reason, now):
    """Supersede a stale decision and report the repair under the waiter's own id.

    ``supersede_decision`` returns the decision block, whose ``id`` is the native gate, while every other record
    this sweep reports names the waiter it settled. One helper keeps a sweep's results keyed by waiter id, so a
    consumer resolving ``r["id"]`` reads the repaired item rather than the gate that lived behind it.
    """
    supersede_decision(store, item["id"], reason=f"waiter={item['id']} gate={gate_id}: {reason}", now=now)
    return {"id": item["id"], "state": "superseded", "gates": [gate_id]}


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
        # An unreadable or offset-less deadline is damage like any other, so it takes the same repair path as a
        # missing one: the sweep returns None for this waiter, repairs it where it can and goes on instead of
        # aborting every other waiter. ``decide`` still refuses the offset-less stamp by name through
        # ``_deadline``, so the operator sees the corrupt record when they try to answer it.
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
    dropped = False
    with _decision_lock(store):
        gates = [g for g in store.gates_for(item["id"]) if g.get("status") == "open"]
        from .activity import activity
        for gate in gates:
            reason = f"superseded: decision record damaged for waiter={item['id']} gate={gate['id']}"
            store.resolve_gate(gate["id"], reason)
            activity("decision.superseded", waiter=item["id"], gate=gate["id"], state="superseded",
                     reason="decision record damaged")
        if "sofa:waiting" in store.issue(item["id"]).get("labels", []):
            store.update(item["id"], remove=["sofa:waiting"])
            dropped = True
    # Report only a real repair: a second sweep over a waiter with no open gate and no
    # `sofa:waiting` label changed nothing, so it must return no entry (the launch wrapper
    # would otherwise emit an incomplete decision.reconciled event and count a repair).
    if not gates and not dropped:
        return []
    # Reported like every other repair in this sweep: the label drop would otherwise be a silent mutation.
    return [{"id": item["id"], "state": "superseded", "gates": [g["id"] for g in gates]}]


def answer(store, gate_id, action, actor, reply):
    """One-action inbox answer: resolve the waiter behind a gate id, then let `decide` write it.

    Only the lookup lives here, so the operator can act from a gate id alone; `decide` stays the
    single owner check and the single decision record, and this path adds no second rule about
    who may answer. An answer offered after the deadline is refused here instead of becoming
    `decide`'s expiry transition: expiry belongs to `tick`, and an offer must not silently turn
    into a different action than the one the caller asked for.
    The sensors are the cases in tests/sofa/test_inbox.py. This path only resolves the gate id,
    pre-checks the record and deadline, and delegates; `supersede_decision` and `_decision_lock` are
    not on it.
    """
    # One lookup from the gate id alone: the gate carries metadata.sofa.waiter, so the operator never has to
    # name the waiting item, and decide keeps the only owner check.
    gate = store.issue(gate_id)
    need(gate.get("type") == "gate", "not a native manual gate")
    # `or {}` catches absence only, so every hop is named before use: a truthy non-mapping written through
    # the store's own scalar-overwrite merge, or by an external edit, must reach the operator as a named
    # refusal rather than a bare AttributeError out of the next `.get`.
    gate_meta = gate.get("metadata") or {}
    need(isinstance(gate_meta, dict), "gate metadata is not a mapping")
    gate_sofa = gate_meta.get("sofa") or {}
    need(isinstance(gate_sofa, dict), "gate metadata.sofa is not a mapping")
    waiter = gate_sofa.get("waiter")
    need(waiter, "gate has no waiting item")
    waiter_meta = store.issue(waiter).get("metadata") or {}
    need(isinstance(waiter_meta, dict), "waiter metadata is not a mapping")
    waiter_sofa = waiter_meta.get("sofa") or {}
    need(isinstance(waiter_sofa, dict), "waiter metadata.sofa is not a mapping")
    d = waiter_sofa.get("decision") or {}
    # The `or {}` fallbacks catch absence only: a truthy non-mapping under `decision` survives them and
    # would raise a bare AttributeError out of d.get("id"), so name the type before the id comparison.
    need(isinstance(d, dict), "decision record is not a mapping")
    need(d.get("id") == gate_id, "gate does not match the waiting decision")
    now = utcnow()
    need(now.utcoffset() is not None, "answer clock must be timezone-aware")
    # A record edited outside this module must not turn the operator's answer into a bare KeyError.
    # `state` absent is malformed, not terminal: `decide` indexes that key directly, so the named
    # refusal has to happen here, before the delegation, or the operator sees a bare KeyError.
    need("state" in d, "decision record has no state")
    waiting = d["state"] == "waiting"
    deadline = d.get("deadline")
    # A waiting record with no deadline is malformed, not elapsed: name it, so the refusal is
    # actionable instead of a bare TypeError raised out of the datetime parse below. Each refusal
    # sits on its own line, one check to one named failure, so a reader can tell which input
    # produces which Refused without following a wrapped condition.
    need(not waiting or deadline, "waiting decision has no deadline")
    if waiting:
        # A present but unparseable deadline is malformed the same way: refuse by name instead of
        # letting ValueError or TypeError escape from the elapsed comparison below.
        try:
            expires = datetime.fromisoformat(deadline)
        except (TypeError, ValueError):
            raise Refused("decision deadline is not a timestamp") from None
        # A parseable but offset-less stamp is naive; comparing it with the aware clock below raises a
        # bare TypeError, so refuse it by name like the unparseable case, one named failure per input.
        need(expires.utcoffset() is not None, "decision deadline is not a timezone-aware timestamp")
        need(now < expires, "decision deadline elapsed")
    # One clock read serves both the pre-check above and decide's expiry coercion. Sampling twice let a
    # wall-clock crossing between the two reads turn an accepted offer into an `expired` record behind the
    # operator's back, which is the silent action substitution the docstring forbids. decide's `*, now=None`
    # keyword takes the caller's instant, so decide stays unchanged and adds no second authorization rule.
    return decide(store, waiter, gate_id, action, actor, reply, now=now)


MAX_OPERATOR_NOTES = 20
MAX_OPERATOR_NOTE_CHARS = 4000


def _operator_actor(actor):
    """The operator name recorded on a console note; a trusted local operator has no session."""
    return text(actor, "actor") if isinstance(actor, str) and actor.strip() else "operator"


def _sofa_metadata(item):
    metadata = item.get("metadata")
    need(isinstance(metadata, dict), "item metadata is not a mapping")
    sofa = metadata.setdefault("sofa", {})
    need(isinstance(sofa, dict), "item metadata.sofa is not a mapping")
    return metadata, sofa


def record_operator_guidance(store, item_id, guidance, actor="operator"):
    """Record step-boundary steering guidance on one work item.

    Guidance is never injected into a running turn: it lives on the item and is carried by the
    next step prompt built at a step boundary. The list is bounded so a console cannot grow an
    item without limit.
    """
    message = text(guidance, "guidance").strip()[:MAX_OPERATOR_NOTE_CHARS]
    entry = {"text": message, "actor": _operator_actor(actor), "at": utcnow().isoformat()}
    with writer(store):
        item = store.issue(item_id)
        need(item.get("status") != "closed", "item is closed")
        metadata, sofa = _sofa_metadata(item)
        existing = sofa.get("operator_guidance")
        entries = list(existing) if isinstance(existing, list) else []
        entries.append(entry)
        sofa["operator_guidance"] = entries[-MAX_OPERATOR_NOTES:]
        store.update(item_id, metadata=metadata)
    return entry


def request_operator_retrospective(store, item_id, reason, human="", actor="operator"):
    """Record an operator retrospective request for delivery at the next step boundary.

    The request stays on the item until an operator replaces or clears it; the next prompt asks
    the step to include an observer perspective and carries any human retrospective verbatim.
    """
    message = text(reason, "reason").strip()[:MAX_OPERATOR_NOTE_CHARS]
    human_text = human.strip()[:MAX_OPERATOR_NOTE_CHARS] if isinstance(human, str) else ""
    entry = {"reason": message, "human": human_text, "actor": _operator_actor(actor),
             "at": utcnow().isoformat()}
    with writer(store):
        item = store.issue(item_id)
        need(item.get("status") != "closed", "item is closed")
        metadata, sofa = _sofa_metadata(item)
        sofa["operator_retrospective"] = entry
        store.update(item_id, metadata=metadata)
    return entry


def _stamp(value):
    """Read one ISO stamp, refusing a value the decision clock cannot be compared with.

    An unreadable or zone-less stamp is a named refusal, not a silent skip: a gate whose reminder or
    deadline cannot be read must not sit past that deadline with nothing recorded, which is the failure the
    field exists to prevent.
    """
    try:
        stamp = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        raise Refused("decision timestamp is unreadable") from None
    need(stamp.utcoffset() is not None, "decision timestamp is not timezone-aware")
    return stamp


def _due(value, now):
    """True when a stored ISO timestamp has passed; an unreadable stamp refuses through ``_stamp``."""
    return now >= _stamp(value)


def _reminded(sofa, decision):
    """True when this decision still holds the reminder its own cycle recorded.

    The marker is matched by gate id rather than by key presence: the reminder lives beside the decision
    record, and a re-opened gate must not be silenced by a marker left from the earlier cycle.
    """
    marker = sofa.get("reminder")
    return isinstance(marker, dict) and marker.get("gate") == decision.get("id")


@contextmanager
def _locked_decision(store, item):
    """Hold the decision locks, hand back the item's fresh record and name its shape.

    The reminder pass and the escalation pass need the same locked re-read and the same refusals for a
    corrupt record; keeping one copy here means a check added for one pass cannot drift away from the other,
    and a reader compares two intents instead of two eight-line preambles.
    """
    with writer(store), _decision_lock(store):
        fresh = store.issue(item["id"])
        sofa = (fresh.get("metadata") or {}).get("sofa") or {}
        need(isinstance(sofa, dict), "waiter metadata.sofa is not a mapping")
        d = sofa.get("decision") or {}
        need(isinstance(d, dict), "decision record is not a mapping")
        yield fresh, sofa, d


def _record_reminder(store, item, now):
    """Record the one reminder a due ``remind_at`` earns, under the locks a decision takes.

    Once-only is the fresh read under ``_decision_lock``: a second pass overlapping this one sees the
    reminder the first wrote and stops, so the operator is reminded once per gate rather than once per
    tick. The pass never answers the gate: the decision stays waiting with its deadline untouched.
    """
    with _locked_decision(store, item) as (fresh, sofa, d):
        if d.get("state") != "waiting" or _reminded(sofa, d):
            return None
        sofa["reminder"] = {"gate": d.get("id"), "owner": d.get("owner"), "at": now.isoformat()}
        fresh.setdefault("metadata", {})["sofa"] = sofa
        persist(store, fresh)
        return sofa["reminder"]


def _escalate(store, item, now):
    """Hand a waiting gate whose deadline passed to the named operator, once.

    The escalation replaces that pass's expiry rather than racing it: expiring would park the work the
    escalation was asked to unblock, so a record carrying ``escalate_to`` is reassigned to that operator and
    left waiting for the answer, with ``escalated_at`` recording when. Once ``escalated_at`` is set every
    later pass leaves the record alone, so a slow answer cannot re-escalate or silently expire it.
    """
    with _locked_decision(store, item) as (fresh, sofa, d):
        if d.get("state") != "waiting" or d.get("escalated_at"):
            return None
        d["owner"] = text(d.get("escalate_to"), "escalation target")
        d["escalated_at"] = now.isoformat()
        sofa["decision"] = d
        fresh.setdefault("metadata", {})["sofa"] = sofa
        persist(store, fresh)
        return d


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
    need(now.utcoffset() is not None, "decision clock must be timezone-aware")
    results = route_risk_approvals(store)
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
            results.append(_repaired(store, item, d["id"], "waiter closed", now))
        elif state == "superseded":
            # ``decide`` replays only approved, denied or expired; the superseded terminal belongs to
            # ``supersede_decision``, which also finishes its history entry and its gate close. Reported by the
            # waiter's own id -- the shape ``_repair_damaged_decision`` reports -- so one sweep's results name the
            # items it repaired instead of each item's gate, whose id lives only in the decision block.
            results.append(_repaired(store, item, d["id"], "waiter left human-gate", now))
        elif state != "waiting":
            # A decision already made but not yet published -- the answer written, the native gate still open --
            # is completed by replaying it through ``decide``.
            replayed = decide(store, item["id"], d["id"], state, d.get("actor"), d.get("answer"), now=now)
            results.append(dict(replayed, waiter=item["id"]) if isinstance(replayed, dict) else replayed)
        elif past_gate:
            # An advanced waiter is repaired before the deadline and the reminder pass: a live question on a
            # waiter that moved on must not be reminded or escalated, and superseding closes its gate and drops
            # the label just as an expiry would.
            results.append(_repaired(store, item, d["id"], "waiter left human-gate", now))
        else:
            # The reminder and the deadline are separate checks, so a record whose remind_at falls after its
            # deadline records both instead of letting the later one hide the earlier.
            if d.get("remind_at") and not _reminded(sofa, d) and _due(d["remind_at"], now):
                _record_reminder(store, item, now)
            if not _due(d["deadline"], now) or d.get("escalated_at"):
                continue
            if d.get("escalate_to"):
                _escalate(store, item, now)
            else:
                results.append(decide(store, item["id"], d["id"], "expired", "sofa-deadline",
                                      "Decision deadline elapsed", now=now))
    return results


def validate_task(store, task, *, resume=False):
    m = task.get("metadata", {}).get("sofa", {})
    issue_type = task.get("issue_type", task.get("type"))
    need(issue_type == "task" and not m.get("untrusted") and m.get("schema_version") == 1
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
    task_criteria = criteria(m["done_criteria"])
    if not diagnostic:
        t, = [t for t in parent["plan"] if derived(m["parent"], "task", t["key"]) == task["id"]]
        need(all((derived(m["parent"], "task", d), "blocks") in required for d in t["depends_on"])
             and m["assessment"] == parent["assessment"], "task diverged from classified plan")
        defined = criteria(parent["done_criteria"])
        need(set(task_criteria) == set(t["criteria"])
             and all(defined.get(key) == c for key, c in task_criteria.items()),
             "criteria differ from issue definition")


def offers(store, actor=None):
    """Return valid native-ready tasks or explicitly identify upstream work, decisions and blockers."""
    if actor is not None:
        text(actor, "actor")
    with writer(store):
        ready, blocked = [], []
        queues = ("rework", "ready-for-implementation")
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
            for proc in p["processes"]
            if proc["name"] in PLANNING_PROCESSES and isinstance(proc.get("in"), str)}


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
    # "revise" is offered here so a design gate can be answered from the command line; the gate itself
    # decides whether it accepts the action (decide refuses it on a gate carrying no `revisit`).
    s.add_argument("action", choices=["approved", "denied", "revise"])
    # Two channels, one answer path: the CLI lists the same rows the web page renders and answers
    # through `inbox.Channel`, which delegates to `decide` above, so the CLI adds no decision rule.
    s = subs.add_parser("inbox")
    s.add_argument("--project", action="append", default=[])
    s.add_argument("--operator", default="")
    inbox = s.add_subparsers(dest="inbox_cmd")
    s = inbox.add_parser("answer")
    for k in ("gate", "actor", "answer"):
        s.add_argument("--" + k, required=True)
    s.add_argument("action", choices=["approved", "denied"])
    a = parser.parse_args()
    store = Store(a.endpoint, a.token_file, a.workspace)
    if a.cmd == "tick":
        result = tick(store)
    elif a.cmd == "decide":
        result = decide(store, a.item, a.gate, a.action, a.actor, a.answer)
    elif a.cmd == "inbox":
        from .inbox import cli_channel, waiting_rows
        projects = a.project or [a.workspace]
        seen: set[Path] = set()
        stores = []
        for p in projects:
            resolved = Path(p).resolve()
            if resolved in seen:
                continue
            seen.add(resolved)
            stores.append(store if resolved == Path(a.workspace).resolve()
                          else Store(a.endpoint, a.token_file, p))
        if a.inbox_cmd == "answer":
            need(len(stores) == 1, "answer needs exactly one project")
            result = cli_channel(stores[0]).answer(a.gate, a.action, a.answer, a.actor)
        else:
            result = []
            for st in stores:
                try:
                    shown = cli_channel(st).render(waiting_rows(st))
                except Refused as exc:
                    raise Refused(f"project {st.workspace}: {exc}") from exc
                result.append({"project": str(st.workspace), "operator": a.operator,
                               "rows": shown})
    elif a.cmd == "report":
        from .profile import load_profile
        result = classification_report(store, load_profile()[0], a.sort)
    else:
        result = offers(store, getattr(a, "actor", None))
    print(encode(result))


if __name__ == "__main__":
    main()
