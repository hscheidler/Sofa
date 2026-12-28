"""Automatic first-pass triage for parked implementation tasks.

Parking stops a loop safely, but most parked work is machine-remediable rather than an operator decision:

- a stale base / baseline-red branch is requeued to `protect-tests`, where Worker fast-forwards it to current
  origin/main and reruns the baseline before deciding it is still red;
- an unresolved merge-conflict park is retried once through `merge`, where a moved main gets a fresh resolver
  round while an unchanged main parks again;
- an exhausted correction/review/guard cycle or a small out-of-scope/protected-test request is sent to the
  independent referee (`implement.referee`) for root-cause analysis and an explicit allow/retry/park decision.

The sweep only transitions tasks, never blindly resets a correction counter: the referee owns that decision and
the repeated-question (no-progression) cap keeps automation bounded. Tasks the referee already parked (reason
starts "referee:") or whose next question repeats an earlier one are left for the operator.
"""
from __future__ import annotations

import re
import subprocess

from .implement import REFEREE_HISTORY, referee_question, referee_question_repeats
from .planning import cursor_labels

FAILED = "sofa:q-failed-work"
READY = "sofa:q-ready-for-implementation"
PULL = "sofa:q-pull-request"
_TASK_ACTIONS = ("referee", "protect-tests", "merge")


def _protected_paths(reason):
    match = re.search(r"guard test\(s\) (.*?) are protected", reason)
    if not match:
        match = re.search(r"the edit\(s\) (.*?) are outside", reason)
    if not match:
        return []
    return [part.strip() for part in match.group(1).split(",") if part.strip()]


def _resume_for(reason):
    lower = reason.lower()
    if any(word in lower for word in ("baseline", "protect", "guard proof", "guard test", "guarded")):
        return "protect-tests"
    return "implement"


def _requeue(store, item, m, labels, action):
    m.setdefault("impl", {})
    rem = m.setdefault("remediation", {})
    rem.setdefault("actions", []).append(action)
    rem["last"] = action
    # RFC 7386 merge removes a key only when the patch carries an explicit null; dropping it from the
    # Python dict would leave the old reason in the persisted record.
    m["park_reason"] = None
    m["next_step"] = action
    # Fresh cursor: only the labels for the chosen continuation survive.
    remove = {FAILED, PULL, READY, *cursor_labels(item)}
    if action == "merge":
        add = {PULL, "sofa:next-merge"}
    elif action == "protect-tests":
        add = {READY, "sofa:next-protect-tests"}
    elif action == "check-build":
        add = {READY, "sofa:next-check-build"}
    else:
        add = {READY, "sofa:next-referee"}
    remove -= add
    store.update(item["id"], metadata={"sofa": m}, add=sorted(add), remove=sorted(remove),
                 set={"assignee": None, "status": "open"})


def _stale_against_main(repo, branch):
    """Return origin/main when the parked task branch does not contain it yet."""
    if not branch:
        return None
    def git(*args):
        result = subprocess.run(["git", "-C", str(repo), *args],
                                capture_output=True, text=True, check=False)
        return result.returncode, result.stdout.strip()
    code, latest = git("rev-parse", "--verify", "origin/main")
    if code != 0 or not latest:
        return None
    code, _ = git("rev-parse", "--verify", "refs/heads/" + branch)
    if code != 0:
        return None
    code, _ = git("merge-base", "--is-ancestor", latest, "refs/heads/" + branch)
    return None if code == 0 else latest


def triage_parked(store, repo, *, limit=5, now=None):
    """Transition up to `limit` parked tasks and return the actions taken as short records."""
    rows = [r for r in store.list(status="open")
            if FAILED in (r.get("labels") or [])
            and ((r.get("metadata") or {}).get("sofa") or {}).get("next_step") == "parked"]
    taken = []
    for item in sorted(rows, key=lambda r: (r.get("priority") if isinstance(r.get("priority"), int) else 99,
                                            str(r.get("updated") or ""), r["id"])):
        if len(taken) >= limit:
            break
        m = (item.get("metadata") or {}).get("sofa") or {}
        impl = m.get("impl") or {}
        reason = str(m.get("park_reason") or "")
        lower = reason.lower()
        rem = m.setdefault("remediation", {})
        if not isinstance(impl, dict):
            continue
        if not impl.get("branch"):
            continue
        # A branch that predates current main carries shared-main test failures that were fixed
        # upstream. Retry it once per new main revision even when the earlier park was a process
        # review request: otherwise the whole failed-work queue stays parked after a shared fix lands.
        stale_main = _stale_against_main(repo, str(impl.get("branch") or ""))
        if stale_main and rem.get("stale_main_retry") != stale_main:
            rem["stale_main_retry"] = stale_main
            _requeue(store, item, m, item.get("labels") or [], "check-build")
            taken.append({"issue": item["id"], "action": "check-build",
                          "cause": "stale task branch behind main"})
            continue
        if (reason.startswith("referee:") or reason.startswith("process review requested")
                or "unprotected" in lower):
            continue
        if "cannot open a pull request" in lower:
            continue
        # One deterministic retry per category; a second park in the same category needs the operator.
        actions = rem.get("actions") or []
        if lower.startswith("baseline checks failed") or lower.startswith("baseline red before any change"):
            if "protect-tests" in actions:
                continue
            _requeue(store, item, m, item.get("labels") or [], "protect-tests")
            taken.append({"issue": item["id"], "action": "protect-tests", "cause": "stale baseline"})
            continue
        if lower.startswith("unresolvable merge conflict"):
            if "merge" in actions:
                continue
            _requeue(store, item, m, item.get("labels") or [], "merge")
            taken.append({"issue": item["id"], "action": "merge", "cause": "fresh main base"})
            continue
        protected_only = bool(re.search(r"guard test\(s\) .*? are protected", reason))
        request = {
            "kind": "protected_test_exception" if protected_only else "correction_limit",
            "reason": reason[:1500],
            "resume": _resume_for(reason),
            "paths": _protected_paths(reason),
        }
        question = referee_question(request)
        asked = list(impl.get("referee_questions") or [])
        if referee_question_repeats(asked, question):
            rem.setdefault("needs_operator", True)
            continue
        rounds = int(impl.get("referee_rounds") or 0)
        impl["referee_rounds"] = rounds + 1
        impl["referee_questions"] = [*asked, question][-REFEREE_HISTORY:]
        impl["referee_request"] = dict(request, round=rounds + 1)
        _requeue(store, item, m, item.get("labels") or [], "referee")
        taken.append({"issue": item["id"], "action": "referee",
                      "kind": request["kind"], "resume": request["resume"]})
    return taken

def triage_held(store, repo, *, limit=5):
    """Release stale inspection holds once and clear closed-item hold labels.

    A held item carries ``sofa:needs-inspection`` plus the exhausted ``sofa:retry:*`` counter that
    caused it.  Clearing the hold and its retry counters gives the item a fresh attempt under the
    current code/config; the marker prevents an automatic loop if the failure is still real.
    Closed items never remain in the controller's alarm list once their stale hold label is gone.
    """
    actions = []
    for item in store.list(status="open"):
        labels = set(item.get("labels") or [])
        if "sofa:needs-inspection" not in labels or len(actions) >= limit:
            continue
        m = (item.get("metadata") or {}).get("sofa") or {}
        rem = m.setdefault("remediation", {})
        if rem.get("held_release"):
            continue
        release = {"issue": item["id"], "cause": "stale inspection hold released",
                   "at": item.get("updated")}
        rem["held_release"] = release
        remove = ["sofa:needs-inspection", *[l for l in labels if l.startswith("sofa:retry:")]]
        store.update(item["id"], metadata={"sofa": m}, remove=sorted(set(remove)),
                     set={"assignee": None, "status": "open"})
        actions.append({"issue": item["id"], "action": "release-hold"})
    for item in store.list(status="closed"):
        labels = set(item.get("labels") or [])
        if "sofa:needs-inspection" in labels and len(actions) < limit:
            store.update(item["id"], remove=["sofa:needs-inspection"])
            actions.append({"issue": item["id"], "action": "clear-closed-hold"})
    return actions

