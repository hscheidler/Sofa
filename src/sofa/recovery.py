"""Recover one coordinator event without treating an acknowledgement, PID, or model alias as evidence."""

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import uuid
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from urllib.error import HTTPError, URLError

from .candidate_checks import REF, _run_checks, checks_pass, clean, file_hash, git
from .storage import StoreError
from .gateway import BudgetExceeded, CredentialsExpired, NotDispatched
from diwan import Ledger, Refused, encode
from .planning import cursor_labels, edges, need, persist, rows, text
from .sandbox import CAPACITY_PROBE


current_operation = ContextVar("sofa_recovery_event", default=None)


class Busy(Refused):
    pass


@contextmanager
def exclusive(path):
    import fcntl
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_CREAT | os.O_NOFOLLOW, 0o600), "rb") as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Busy("active worker owns " + str(path)) from None
        yield handle


def proc_identity(pid):
    try:
        state, *fields = (Path("/proc") / str(pid) / "stat").read_text().rsplit(")", 1)[1].split()
        if state != "Z":
            return Path("/proc/sys/kernel/random/boot_id").read_text().strip() + ":" + fields[18]
    except (FileNotFoundError, ProcessLookupError):
        pass
    return None


def cursor(m):
    d = m["delivery"]
    return [m["next_step"], d["head"], d["round"], d["version"]]


def audit_check(check, head, phase):
    root = Path(check["directory"])
    need(check.get("complete") and (check["revision"], check["phase"]) == (head, phase)
         and check["passed"] == checks_pass(check, head, phase), "invalid revision-bound check")
    files = check["files_sha256"]
    expected = {r["name"] + ".log" for r in check["checks"]}
    if check["passed"]:
        expected.add("unit-inventory.xml")
    need(expected <= files.keys() and all(Path(k).name == k and not (root/k).is_symlink()
         and (root/k).is_file() and file_hash(root/k) == h for k, h in files.items()), "check evidence changed")


class Operation:
    def __init__(self, controller, event):
        self.controller, self.id = controller, event
        self.ledger, self.state = controller.ledger, controller.worker.state

    def progress(self, db):
        db.execute("UPDATE recovery_ops SET progress=? WHERE id=?", (time.time(), self.id))

    @staticmethod
    def provider_health(gateway, route):
        try:
            gateway.health(route)
        except HTTPError as exc:
            if exc.code in (401, 403):
                raise CredentialsExpired("deployment authorization refused") from exc
            if exc.code == 429 or exc.code >= 500:
                raise NotDispatched("deployment unavailable at preflight") from exc
            raise
        except (URLError, ConnectionError) as exc:
            raise NotDispatched("deployment unavailable at preflight") from exc

    def prepare_tree(self, tree, head):
        with self.ledger.transaction() as db:
            attempts = list(db.execute("SELECT directory FROM check_attempts WHERE event=? AND tree=? AND state='started'",
                                       (self.id, str(tree))))
            edit = db.execute("SELECT revision FROM recovery_edits WHERE event=? AND tree=? AND parent=?",
                              (self.id, str(tree), head)).fetchone()
        for row in attempts:
            out = Path(row[0])
            with exclusive(out / ".active"):
                # A killed runner may leave only its empty mountpoints; never discard local edits.
                if (out / "mountpoints.json").is_file():
                    for n, ino in json.loads((out / "mountpoints.json").read_text()).items():
                        need(n in ("build", "build.log"), "invalid check mountpoint")
                        p = tree / n
                        if p.exists():
                            need(not p.is_symlink() and p.stat().st_ino == ino, "changed mountpoint: " + str(p))
                            if n == "build":
                                p.rmdir()
                            else:
                                need(p.stat().st_size == 0, "changed build log mountpoint")
                                p.unlink()
        if edit and git(tree, "rev-parse", "HEAD") == edit[0]:
            clean(tree, edit[0])
            git(tree, "checkout", "--quiet", "--detach", head)

    def edit(self, tree, parent, rev, edits):
        with self.ledger.transaction() as db:
            db.execute("INSERT OR IGNORE INTO recovery_edits VALUES(?,?,?,?,?)",
                       (self.id, str(tree), parent, rev, edits))
            recorded, original = db.execute("SELECT revision,edits FROM recovery_edits WHERE event=? AND tree=? "
                                            "AND parent=?", (self.id, str(tree), parent)).fetchone()
            need(original == edits and git(tree, "rev-parse", recorded + "^{tree}") ==
                 git(tree, "rev-parse", rev + "^{tree}"), "conflicting recovered edit")
            return recorded

    def check(self, tree, revision, phase, options):
        clean(tree, revision)
        key = encode([self.id, str(tree), revision, phase, options])
        with self.ledger.transaction() as db:
            last = db.execute("SELECT * FROM check_attempts WHERE key=? ORDER BY rowid DESC LIMIT 1", (key,)).fetchone()
        if last:
            out = Path(last["directory"])
            with exclusive(out / ".active"):
                manifest = out / "manifest.json"
                proof = json.loads(manifest.read_text()) if manifest.exists() else {}
                if proof.get("complete"):
                    need(not last["seal"] or file_hash(manifest) == last["seal"], "completed check manifest changed")
                    need(proof["directory"] == str(out) and proof["allow_crc_skip"] == options["allow_crc_skip"],
                         "check input mismatch")
                    audit_check(proof, revision, phase)
                    if not any(r["exit"] in (124, 126, 127, 137) for r in proof["checks"]):
                        with self.ledger.transaction() as db:
                            db.execute("UPDATE check_attempts SET state='reused',seal=? WHERE directory=?",
                                       (file_hash(manifest), str(out)))
                            self.progress(db)
                        return proof
                need(last["state"] not in ("finished", "reused") or proof.get("complete"),
                     "completed check evidence missing; do not repeat silently")
        out = self.state / (phase + "-" + uuid.uuid4().hex)
        out.mkdir(mode=0o700)
        with exclusive(out / ".active") as lock:
            with self.ledger.transaction() as db:
                if last:
                    db.execute("UPDATE check_attempts SET state='waste' WHERE directory=?", (last["directory"],))
                    self.ledger.event(db, "repeated-check", encode({"event": self.id, "prior": last["directory"]}))
                db.execute("INSERT INTO check_attempts VALUES(?,?,?,?,?,'started',NULL)",
                           (key, self.id, str(tree), revision, str(out)))
                self.progress(db)
            proof = _run_checks(tree, revision, phase, out=out, lock_fd=lock.fileno(), **options)
            audit_check(proof, revision, phase)
            with self.ledger.transaction() as db:
                db.execute("UPDATE check_attempts SET state='finished',seal=? WHERE directory=?",
                           (file_hash(out / "manifest.json"), str(out)))
                self.progress(db)
            return proof


def capacity_failure(limits, available):
    for resource, required in (("cpu", limits["cpu"]), ("memory", limits["memory_bytes"] +
                               limits["min_free_memory_bytes"]), ("disk", limits["workspace_bytes"] +
                               limits["min_free_disk_bytes"])):
        if available[resource] < required:
            return dict(resource=resource, required=required, available=available[resource])
    return None


class Recovery:
    """Single-project operator facade. Coordinator submits; a separately restartable runner executes."""

    def __init__(self, worker, *, stall_seconds, retry_delays=()):
        self.worker, self.ledger = worker, worker.ledger
        self.delays = retry_delays if isinstance(retry_delays, dict) else {"default": tuple(retry_delays)}
        need(type(stall_seconds) is int and stall_seconds > 0 and all(isinstance(delays, (tuple, list)) and
             all(type(v) is int and v > 0 for v in delays) for delays in self.delays.values()), "invalid stall/backoff bounds")
        self.stall = stall_seconds
        with self.ledger.transaction() as db:
            for ddl in (
                "recovery_ops(id TEXT PRIMARY KEY,item TEXT,pin TEXT,state TEXT,attempt INTEGER,due REAL,"
                "progress REAL,pid INTEGER,identity TEXT,result TEXT,reason TEXT)",
                "recovery_edits(event TEXT,tree TEXT,parent TEXT,revision TEXT,edits TEXT,PRIMARY KEY(event,tree,parent))",
                "check_attempts(key TEXT,event TEXT,tree TEXT,revision TEXT,directory TEXT PRIMARY KEY,state TEXT,seal TEXT)",
            ):
                db.execute("CREATE TABLE IF NOT EXISTS " + ddl)
            db.execute("CREATE UNIQUE INDEX IF NOT EXISTS recovery_slot ON recovery_ops((1)) WHERE "
                       "state IN ('submitted','running','backoff')")

    @classmethod
    def from_profile(cls, worker):
        b = worker.bundles["implement"]
        return cls(worker, stall_seconds=b["stall_seconds"], retry_delays=b["recovery_retries"])

    def submit(self, item, event, *, open_review=None):
        need(re.fullmatch(r"[a-zA-Z0-9_.-]{1,128}", event), "expected stable coordinator event ID")
        with self.ledger.transaction() as db:
            old = db.execute("SELECT item,pin FROM recovery_ops WHERE id=?", (event,)).fetchone()
            if old:
                need(old["item"] == item and json.loads(old["pin"])["open_review"] == open_review,
                     "conflicting coordinator event")
                return event
            self.ledger.check_holds(db)
            need(not db.execute("SELECT 1 FROM recovery_ops WHERE state IN ('submitted','running','backoff')").fetchone(),
                 "outstanding coordinator event")
            need(not db.execute("SELECT paused FROM pool").fetchone()[0] and not db.execute(
                "SELECT 1 FROM runs WHERE state IN ('reserved','publishing')").fetchone(),
                "paused or occupied Chufu pool")
            task = self.worker.store.issue(item)
            m = task["metadata"]["sofa"]
            need(task.get("assignee") == self.worker.actor and task["status"] == "in_progress" or
                 not task.get("assignee") and task["status"] == "open" and "sofa:q-pull-request" in task["labels"]
                 and m.get("decision", {}).get("state") == "approved",
                 "event requires an owned claim or an approved review handoff")
            need(m["next_step"] not in ("parked", "closed-successful", "human-gate")
                 and (type(open_review) is bool if m["next_step"] == "review-prepare" else open_review is None),
                 "cursor requires a different coordinator action")
            pin = dict(cursor=cursor(m), open_review=open_review, stall=self.stall,
                       delays=self.delays.get(m["next_step"], self.delays.get("default", ())))
            db.execute("INSERT INTO recovery_ops VALUES(?,?,?,'submitted',0,0,?,NULL,NULL,NULL,NULL)",
                       (event, item, encode(pin), time.time()))
        return event

    def capacity(self, items):
        available = json.loads(subprocess.check_output([sys.executable, "-c", CAPACITY_PROBE, str(self.worker.state)]))
        limits = self.worker.bundles["implement"]["host_limits"]
        failure = capacity_failure(limits, available)
        if not failure:
            used = int(subprocess.check_output(["du", "--bytes", "--summarize", "--one-file-system", "--",
                                                self.worker.state]).split(b"\t", 1)[0])
            if used >= limits["workspace_bytes"]:
                failure = dict(resource="workspace_bytes", limit=limits["workspace_bytes"], used=used)
        if failure:
            self.ledger.hold("capacity", dict(blocked=items, **failure))
            raise Refused("resource reserve: " + encode(failure))

    def inspect(self):
        """Read actual native links/claims/gates and Git, not a saved 'healthy' flag."""
        store, root = self.worker.store, self.worker.state
        items = rows(store, "--all")
        by_id = {i["id"]: i for i in items}
        def lookup(iid):
            # Native list omits infrastructure issues (including gates), even with --all.
            if iid not in by_id:
                try:
                    by_id[iid] = store.issue(iid)
                except StoreError as exc:
                    if exc.status != 404:
                        raise
                    by_id[iid] = {}
            return by_id[iid]
        issues = []
        with self.ledger.transaction() as db:
            deliveries = list(db.execute("SELECT * FROM deliveries ORDER BY rowid"))
            corrections = dict(db.execute("SELECT item,count(*) FROM corrections GROUP BY item"))
            active = list(db.execute("SELECT id,item,state,pin FROM runs WHERE state IN ('reserved','publishing')"))
            for row in db.execute("SELECT r.item,q.id FROM requests q JOIN runs r ON r.id=q.run WHERE "
                                  "(q.state='pending' AND r.state!='reserved') OR "
                                  "(q.state='settled' AND (q.receipt IS NULL OR q.actual IS NULL OR q.cost IS NULL))"):
                issues.append([row[0], "invalid or unresolved usage " + row[1]])
            ops = {r["item"]: r for r in db.execute("SELECT * FROM recovery_ops WHERE state='running'")}
        target = git(root / "repo.git", "rev-parse", REF)
        origin = root / "origin.json"
        if not origin.is_file() or json.loads(origin.read_text()) != dict(ref=REF, base=deliveries[0]["base"]
                                                                         if deliveries else target):
            issues.append(["experiment", "missing or inconsistent starting revision"])
        for index, row in enumerate(deliveries):
            if (row["repo"] != str(root / "repo.git") or row["item"] not in by_id or
                    (index and deliveries[index-1]["head"] != row["base"])):
                issues.append([row["item"], "accepted revision lineage mismatch"])
        if deliveries:
            last = deliveries[-1]
            if target not in ([last["head"], last["base"]] if last["state"] == "prepared" else [last["head"]]):
                issues.append([last["item"], "experiment ref differs from accepted ledger"])
        for item in items:
            iid = item["id"]
            m = item.get("metadata", {}).get("sofa", {})
            d, decision = m.get("delivery"), m.get("decision")
            if decision:
                gate = lookup(decision["id"])
                next_step = m.get("next_step")
                stale_wait = (decision.get("state") == "waiting"
                              and (next_step not in (None, "human-gate") or item.get("status") == "closed"))
                if gate.get("type") != "gate" or gate["status"] != ("open" if decision["state"] == "waiting" else "closed") or (
                        decision["id"], "blocks") not in edges(store, iid) or stale_wait:
                    issues.append([iid, "decision and native gate disagree: waiter=" + iid
                                   + " decision=" + str(decision.get("id"))
                                   + " gate=" + str(gate.get("id"))
                                   + " decision.state=" + str(decision.get("state"))
                                   + " gate.status=" + str(gate.get("status"))
                                   + " next_step=" + str(next_step)])
            if not d:
                if item.get("assignee") == self.worker.actor:
                    issues.append([iid, "incomplete native claim"])
                continue
            tree = root / ("task-" + hashlib.sha256(iid.encode()).hexdigest()[:32])
            try:
                if m["next_step"] == "closed-successful":
                    need(any(r["item"] == iid and r["head"] == d["head"] and r["state"] == "accepted"
                             for r in deliveries), "closed candidate absent from ledger")
                    continue  # retention can discard a closed tree, not its outcome
                need(d["workspace"] == tree.name and d["version"] == self.worker.version and tree.is_dir()
                     and git(tree, "rev-parse", "--path-format=absolute", "--git-common-dir") == str(root/"repo.git"),
                     "missing workspace or changed configuration")
                links = edges(store, iid)
                need(set(map(tuple, m["required_links"])) <= links, "required dependency missing")
                if item.get("assignee") == self.worker.actor:
                    from .decisions import validate_task
                    validate_task(store, item, resume=True)
                    need(item["status"] == "in_progress" and all(lookup(i).get("status") == "closed"
                         for i, kind in links if kind == "blocks"), "claim has unmet dependency")
                elif m["next_step"] not in ("closed-successful", "human-gate", "parked"):
                    need(not item.get("assignee") and ("sofa:q-rework" in item["labels"] or
                         "sofa:q-pull-request" in item["labels"]), "missing or foreign delivery claim")
                if iid not in ops:
                    clean(tree, d["head"])
                    need(corrections.get(iid, 0) == d["round"], "correction count mismatch")
                for field in ("precheck", "merge_check"):
                    if proof := d.get(field):
                        need(proof["revision"] == d["head"] and json.loads(
                            (Path(proof["directory"])/"manifest.json").read_text()) == proof, "stale check manifest")
                        if proof.get("complete"):
                            audit_check(proof, d["head"], "merge" if field == "merge_check" else "check-build")
            except (Refused, OSError, subprocess.CalledProcessError, ValueError, KeyError) as exc:
                issues.append([iid, str(exc)])
        for run in active:
            op = ops.get(run["item"])
            if not op or json.loads(run["pin"]).get("recovery_event") != op["id"]:
                issues.append([run["item"], "reconcile active reservation " + run["id"]])
        return issues

    def reconcile(self):
        if problems := self.inspect():
            self.ledger.hold("reconcile", problems)
            raise Refused("reconcile before dispatch: " + encode(problems))

    def claim(self):
        from .decisions import offers
        with exclusive(self.worker.state / "recovery.lock"):
            self.reconcile()
            self.capacity(offers(self.worker.store).get("tasks", []))
            return self.worker.claim()

    def resume_capacity(self, actor):
        text(actor, "operator")
        need(actor == self.worker.bundles["implement"]["policy"]["owner"], "only the named owner can resume")
        with exclusive(self.worker.state / "recovery.lock"):
            hold = self.ledger.holds()["capacity"]
            self.capacity(hold["blocked"])
            self.reconcile()
            self.ledger.unhold("capacity", actor)

    def _park(self, op, reason, *, hold=None):
        task = self.worker.store.issue(op["item"])
        m = task["metadata"]["sofa"]
        m.update(next_step="parked", park_reason=reason, recovery_event=op["id"],
                 recovery_resume=json.loads(op["pin"])["cursor"][0],
                 notification=dict(recipient=self.worker.bundles["implement"]["policy"]["owner"], reason=reason))
        need(task.get("assignee") == self.worker.actor, "cannot park a foreign claim")
        if hold:
            self.ledger.hold(hold, dict(item=op["item"], event=op["id"], reason=reason))
        persist(self.worker.store, task, actor=self.worker.actor, remove=cursor_labels(task),
                add=["sofa:q-failed-work", "sofa:notify"])
        return self._finish(op["id"], "parked", reason)

    def _finish(self, event, result, reason=None):
        with self.ledger.transaction() as db:
            db.execute("UPDATE recovery_ops SET state=?,result=?,progress=?,reason=? WHERE id=?",
                       ("parked" if result == "parked" else "done", result, time.time(), reason, event))
        return result

    def execute(self, event):
        with exclusive(self.worker.state / "recovery.lock"), exclusive(self.worker.state / "delivery.lock"):
            with self.ledger.transaction() as db:
                op = db.execute("SELECT * FROM recovery_ops WHERE id=?", (event,)).fetchone()
                need(op is not None, "unknown coordinator event")
                if op["state"] in ("done", "parked", "repaired"):
                    return op["result"]
                need(op["due"] <= time.time(), "provider backoff until " + str(op["due"]))
            pin = json.loads(op["pin"])
            task = self.worker.store.issue(op["item"])
            m = task["metadata"]["sofa"]
            self.reconcile()
            if m.get("recovery_event") == event and cursor(m) != pin["cursor"]:
                if m["next_step"] == "closed-successful" and task["status"] != "closed":
                    self.worker.store.close(task["id"], "Accepted experiment revision " + m["delivery"]["head"])
                result = ("human-gate" if m.get("decision", {}).get("recovery_event") == event else m["next_step"])
                return self._finish(event, result, m.get("park_reason") if result == "parked" else None)
            need(cursor(m) == pin["cursor"], "event cursor diverged")
            self.capacity([task["id"]])
            with self.ledger.transaction() as db:
                reserved = db.execute("SELECT id FROM runs WHERE state='reserved' AND "
                                      "json_extract(pin,'$.recovery_event')=?", (event,)).fetchone()
            if reserved:
                run = reserved["id"]
                sent = [r for r in self.ledger.usage(run) if r["state"] != "not-sent"]
                if sent:
                    return self._park(op, "outcome unavailable; inspect receipts for " + run,
                                      hold="unknown-request")
                self.ledger.cancel(run, "interrupted before inference; no provider charge")
            with self.ledger.transaction() as db:
                self.ledger.check_holds(db)
                need(not db.execute("SELECT paused FROM pool").fetchone()[0], "project budget/health pause")
                db.execute("UPDATE recovery_ops SET state='running',progress=?,pid=?,identity=? WHERE id=?",
                           (time.time(), os.getpid(), proc_identity(os.getpid()), event))
            token = current_operation.set(Operation(self, event))
            try:
                result = self.worker._advance(task["id"], pin["open_review"])
            except BudgetExceeded:
                raise
            except Refused as exc:
                with self.ledger.transaction() as db:
                    pending = db.execute("SELECT q.id FROM requests q JOIN runs r ON r.id=q.run "
                                         "WHERE json_extract(r.pin,'$.recovery_event')=? AND r.state='reserved' "
                                         "AND q.state IN ('pending','settled')",
                                         (event,)).fetchone()
                if pending:
                    return self._park(op, "outcome unavailable; inspect request " + pending["id"], hold="unknown-request")
                with self.ledger.transaction() as db:
                    db.execute("UPDATE recovery_ops SET reason=? WHERE id=?", (str(exc), event))
                raise
            except NotDispatched as exc:
                credentials = isinstance(exc, CredentialsExpired)
                reason = "deployment authorization expired" if credentials else "provider unavailable: " + type(exc).__name__
                # Only definitive pre-dispatch failures can be retried. A pending receipt is not a refusal.
                with self.ledger.transaction() as db:
                    uncertain = db.execute("SELECT 1 FROM requests q JOIN runs r ON r.id=q.run WHERE "
                                           "json_extract(r.pin,'$.recovery_event')=? AND q.state='pending'", (event,)).fetchone()
                if uncertain or credentials or op["attempt"] >= len(pin["delays"]):
                    return self._park(op, reason, hold="unknown-request" if uncertain else
                                      "credentials" if credentials else None)
                with self.ledger.transaction() as db:
                    db.execute("UPDATE recovery_ops SET state='backoff',attempt=attempt+1,due=?,reason=?,progress=? "
                               "WHERE id=?", (time.time()+pin["delays"][op["attempt"]], reason, time.time(), event))
                return "backoff"
            finally:
                current_operation.reset(token)
            return self._finish(event, result)

    def repair(self, event, actor):
        """Reclaim only a definitively parked infrastructure step. Never clear uncertain spend."""
        text(actor, "repair owner")
        need(actor == self.worker.bundles["implement"]["policy"]["owner"], "only the named owner can repair")
        with exclusive(self.worker.state / "recovery.lock"), exclusive(self.worker.state / "delivery.lock"):
            with self.ledger.transaction() as db:
                op = db.execute("SELECT * FROM recovery_ops WHERE id=? AND state='parked'", (event,)).fetchone()
                need(op and not db.execute("SELECT 1 FROM requests WHERE state='pending'").fetchone()
                     and not db.execute("SELECT 1 FROM runs WHERE state IN ('publishing','reserved')").fetchone(),
                     "unresolved reservation or unknown parked operation")
            task = self.worker.store.issue(op["item"])
            m = task["metadata"]["sofa"]
            need(m.get("recovery_event") == event and m.get("recovery_resume") and m["next_step"] == "parked",
                 "repair not applicable")
            pin = json.loads(op["pin"])
            self.capacity([task["id"]])
            self.reconcile()
            route = self.worker.select_route(pin["cursor"][0], 0)
            self.worker.gateway.health(route)
            held = self.ledger.holds()
            need(set(held) <= {"credentials"}, "other recovery holds remain")
            if "credentials" in held:
                need(held["credentials"]["event"] == event, "credential hold belongs to another event")
                self.ledger.unhold("credentials", actor)
            need(not self.ledger.holds(), "other recovery holds remain")
            m["next_step"] = m.pop("recovery_resume")
            m["repair"] = dict(event=event, actor=actor, previous=m.pop("park_reason"))
            self.worker.store.update(task["id"], metadata=task["metadata"],
                                     set={"assignee": self.worker.actor, "status": "in_progress"},
                                     remove=["sofa:q-failed-work", "sofa:notify"],
                                     guard={"status": "open", "assignee": None})
            with self.ledger.transaction() as db:
                db.execute("UPDATE recovery_ops SET state='repaired',progress=? WHERE id=?", (time.time(), event))
                self.ledger.event(db, "repair-task", encode(dict(item=task["id"], event=event, actor=actor)))


def health(ledger, *, now=None):
    """Independent probe: distinguish runner death (including PID reuse) from no useful progress."""
    now = time.time() if now is None else now
    with ledger.transaction() as db:
        ops = [dict(r) for r in db.execute("SELECT * FROM recovery_ops WHERE state NOT IN ('done','repaired') "
                                           "ORDER BY rowid DESC")]
        for op in ops:
            if op["state"] != "running":
                continue
            for row in db.execute("SELECT directory FROM check_attempts WHERE event=? AND state='started'", (op["id"],)):
                for path in Path(row[0]).glob("*.log"):
                    op["progress"] = max(op["progress"], path.stat().st_mtime)
            if proc_identity(op["pid"]) != op["identity"]:
                op["health"] = "runner-lost"
            elif now - op["progress"] >= json.loads(op["pin"])["stall"]:
                op["health"] = "stalled"
            else:
                op["health"] = "running"
        waste = [r[0] for r in db.execute("SELECT directory FROM check_attempts WHERE state='waste'")]
    return dict(operations=ops, holds=ledger.holds(), repeated_checks=waste)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Probe recovery from outside the runner; never dispatch.")
    parser.add_argument("ledger")
    status = health(Ledger(parser.parse_args().ledger))
    print(json.dumps(status, indent=2))
    sys.exit(int(bool(status["holds"]) or any(r.get("health") in ("stalled", "runner-lost") for r in status["operations"])))
