"""Chufu M1.6: freeze an offer, drive one recoverable turn, and report a dated experiment."""

import argparse
import json
import sqlite3
import subprocess
import time
import uuid
from contextlib import closing
from pathlib import Path

from .baseline import CHECKS, save
from .candidate_checks import REF, checks_pass, git
from .decisions import offers, recover_projections, refill, tick
from .delivery import digest
from .experiment_report import seconds, summarize
from .intake import import_records, proposals, sha256
from diwan import Ledger, Refused, encode, units
from .planning import need, rows, text, utcnow
from .recovery import Busy, exclusive


def prepare(checkout, output, operator, baseline, base_check, *, inside_container=False):
    """No work store, credentials, model calls, or live start timestamp."""
    from .operator import blockers, resolve
    from .profile import load_profile, load_yaml
    from .sandbox import InsideChufu, Sandbox
    checkout, output = checkout.resolve(strict=True), output.resolve()
    need(not output.is_relative_to(checkout), "evidence must be outside the developer checkout")
    box = (InsideChufu if inside_container else Sandbox)(checkout)
    base = box.revision("HEAD")
    snapshot = box.read("cat", "TODO.md")
    offered = [r["id"] for r in proposals(snapshot, base)]
    need(offered and box.revision("HEAD") == base, "empty offer or checkout revision changed during capture")
    profile, versions = load_profile()
    settings = load_yaml(operator.read_bytes()) if operator else {}
    capacity = box.capacity()
    reasons = blockers(profile, settings, capacity)
    version = None if reasons else sha256(json.dumps({"profile": resolve(profile, settings), "versions": versions},
                                                     sort_keys=True, allow_nan=False).encode())
    proofs = {}
    if baseline:
        raw = baseline.read_bytes()
        b = json.loads(raw)
        proofs["baseline"] = dict(sha256=sha256(raw), base=b["base_revision"], verdict=b["baseline"],
                                  blockers=b["baseline_blockers"], allow_crc_skip=b.get("allow_crc_skip", False))
    if not baseline or not (b["mode"] == "baseline" and b["baseline"] == "passed" and b["base_revision"] == base
            and [(c["name"], c["command"], c["revision"], c["status"], c["exit_code"], c["diagnostics"])
                 for c in b["checks"]] == [(name, cmd, base, "passed", 0, []) for name, cmd, _ in CHECKS]):
        reasons.append("missing passing M1.0 baseline at the selected base")
    if base_check:
        raw = base_check.read_bytes()
        c = json.loads(raw)
        proofs["application_and_suite"] = dict(sha256=sha256(raw), base=c["revision"], verdict=c["passed"],
                                              allow_crc_skip=c["allow_crc_skip"])
    if not base_check or not (c["passed"] and checks_pass(c, base, "check-build")):
        reasons.append("missing passing unchanged-base application link and full unit suite")
    result = dict(schema=1, kind="live-chufu", captured_at=utcnow().isoformat(), started_at=None,
                  base=base, todo_sha256=sha256(snapshot), offered=offered, container=box.id, capacity=capacity,
                  limits={k: settings[k] for k in ("hard_limit_usd", "soft_limit_usd", "budget_classes",
                          "host_limits", "recovery_limits", "step_timeout", "stall_timeout") if k in settings},
                  profile_version=version, evidence=proofs, blockers=reasons,
                  status="blocked-before-start" if reasons else "prepared-not-started")
    output.mkdir(parents=True, exist_ok=False)
    (output/"TODO.md").write_bytes(snapshot)
    save(output, result)
    return result


def _records(store, manifest, status):
    native = {r["id"]: r for r in rows(store, "--all")}
    parents = set(manifest["offered"])
    scoped = set(parents)
    for iid in parents:
        m = native[iid]["metadata"]["sofa"]
        src = m["source"]
        need((src["revision"], src["snapshot_sha256"]) == (manifest["base"], manifest["todo_sha256"]),
             "different TODO revision or snapshot: " + iid)
        scoped.update(m.get("planned_tasks", []))
        scoped.update(m.get("diagnostics", []))
    need(scoped <= native.keys(), "offered work or a linked child is missing")
    reasons = {r["item"]: r["reason"] for r in status["blockers"]}
    result = {}
    for iid, item in native.items():
        labels = item.get("labels", [])
        m = item.get("metadata", {}).get("sofa", {})
        if iid not in scoped:
            need(not (m.get("source") or m.get("parent") or item.get("assignee") or
                      any(k.startswith("sofa:q-") for k in labels)), "foreign work in experiment: " + iid)
            continue
        need(iid in parents or m["parent"] in parents, "unrelated planned task")
        d = m.get("delivery", {})
        step = m.get("next_step")
        reason = m.get("park_reason") if step == "parked" else (
            m.get("decision") if step == "human-gate" else reasons.get(iid) if not item.get("assignee") else None)
        if item.get("status") == "closed":
            # A terminal bead can retain a historical queue label, but a raw native close isn't a Sofa outcome.
            reason = None if step in ("closed", "closed-successful") else "closed outside the Sofa protocol"
        elif step == "review-prepare":
            reason = "awaiting coordinator review judgement"
        result[iid] = dict(status=item["status"], assignee=item.get("assignee"), step=step, reason=reason,
                           children=m.get("planned_tasks", []) + m.get("diagnostics", []),
                           claimed_once=bool(d or m.get("step_runs") or m.get("failed_run")),
                           head=d.get("head"), evidence=digest(d) if d else None, closed_at=item.get("closed_at"),
                           precheck=d.get("precheck"), merge_check=d.get("merge_check"))
    return result


def _sqlrows(db, query):
    return [dict(r) for r in db.execute(query)]


def _backup_due(db, manifest):
    if manifest["kind"] == "fixture":
        return False
    from .backup import seconds as policy_seconds
    last = db.execute("SELECT detail FROM events WHERE kind='backup-receipt' ORDER BY rowid DESC LIMIT 1").fetchone()
    return not last or not 0 <= time.time() - json.loads(last[0])["timestamp"] <= policy_seconds(
        manifest["limits"]["recovery_limits"], "backup_interval")


def read_point(path):
    with closing(sqlite3.connect(Path(path).resolve(strict=True).as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        row = db.execute("SELECT point FROM experiment WHERE id=1").fetchone()
        need(row and row[0], "no experiment checkpoint; observe the initialized experiment first")
        point = json.loads(row[0])
        point["followups"] = [json.loads(r[0]) for r in db.execute("SELECT detail FROM followup ORDER BY rowid")]
        return point


def followup(path, item, head, kind, reference, actor):
    """Operator attribution, not an inference from a commit title or an unrelated backlog defect."""
    with Ledger(path).transaction() as db:
        p = json.loads(db.execute("SELECT point FROM experiment WHERE id=1").fetchone()[0])
        need(kind in ("checked", "defect", "revert") and text(reference, "follow-up evidence")
             and text(actor, "observer") and any(r["item"] == item and r["head"] == head for r in p["deliveries"])
             and p["items"][item]["closed_at"], "follow-up needs a closed accepted candidate")
        key = encode([item, head, kind, reference])
        if not db.execute("SELECT 1 FROM followup WHERE key=?", (key,)).fetchone():
            at = utcnow().isoformat()
            seconds(p["items"][item]["closed_at"], at)
            db.execute("INSERT INTO followup VALUES(?,?)", (key, encode(dict(item=item, head=head, kind=kind,
                reference=reference, actor=actor, at=at))))


class Experiment:
    """Single experiment owner. Invoke turn() from the coordinator; each call is bounded to one transition."""

    def __init__(self, control, planner, checkout):
        self.control, self.worker, self.ledger = control, control.worker, control.ledger
        self.store, self.planner, self.checkout = self.worker.store, planner, Path(checkout).resolve(strict=True)
        instance = self.worker.state.parent
        need(self.worker.state == instance/"state" and self.store.workspace == instance/"issues" and
             not instance.is_relative_to(self.checkout) and not self.checkout.is_relative_to(instance),
             "use a dedicated instance with sibling state and issues outside the checkout")
        self.config = self.worker.state/"config"
        self.config.mkdir(mode=0o700, exist_ok=True)
        self.lock = self.config/"experiment.lock"
        self.path = self.worker.state/"ledger.db"
        self.version = digest([self.worker.version, planner, str(self.checkout)])
        need(self.ledger.uri == self.path.as_uri() + "?mode=rw", "experiment must use its own M1 ledger")

    def _check_live_runtime(self, m):
        if m["kind"] == "live-chufu":
            from .gateway import LiteLLM
            from .opencode import run_turn
            need(self.checkout == Path("/workspaces/b-tree") and isinstance(self.worker.gateway, LiteLLM) and
                 self.worker.transport is run_turn, "live activation and resume require the real local transport")

    def start(self, prepared, *, owner):
        """New isolated instance; accept a replay of an interrupted import, not pre-existing completed work."""
        m = json.loads((prepared/"manifest.json").read_bytes())
        snapshot = (prepared/"TODO.md").read_bytes()
        records = proposals(snapshot, m["base"])
        need(m["kind"] in ("live-chufu", "fixture") and m["status"] == "prepared-not-started" and not m["blockers"]
             and sha256(snapshot) == m["todo_sha256"] and m["offered"] == [r["id"] for r in records] and records,
             "unready or changed experiment offer")
        w = self.worker
        impl = w.bundles["implement"]
        bundles = [*w.bundles.values(), *(v for queue in self.planner.values() for v in queue.values())]
        need(owner == impl["policy"]["owner"] and all(b["version"] == m["profile_version"] and
             b["policy"]["owner"] == owner and b["host_limits"] == m["limits"]["host_limits"] for b in bundles),
             "owner, operator limits or frozen profile differ from preparation")
        self._check_live_runtime(m)
        if m["kind"] == "live-chufu":
            b, c = (m["evidence"][k] for k in ("baseline", "application_and_suite"))
            need(b["base"] == c["base"] == m["base"] and b["verdict"] == "passed" and c["verdict"] is True
                 and (w.rules["allow_crc_skip"] or not (b["allow_crc_skip"] or c["allow_crc_skip"])),
                 "live activation requires passing base evidence under the pinned skip policy")
        implementer = w.select_route("implement", 0)
        verifiers = [w.select_route(step, 0) for step in ("protect-tests", "verify-done", "verify-quality",
                                                           "adversarial-review")]
        for step, route in zip(("implement", "protect-tests", "verify-done", "verify-quality", "adversarial-review"),
                               [implementer, *verifiers]):
            need(route in w.bundles[step]["routes"] and route["provider"] == "strata",
                 "missing source-authorized local deployment for " + step)
            w.gateway.health(route)
        need(all(r["model"] != implementer["model"] for r in verifiers) and all(
             any(r["provider"] == "strata" and r["model"] != implementer["model"] for r in b["routes"])
             for steps in self.planner.values() for b in steps.values() if b["step"] == "define-done"),
             "independent local implementation and verification models required")
        with exclusive(self.lock):
            with self.ledger.transaction() as db:
                db.execute("CREATE TABLE IF NOT EXISTS experiment(id INTEGER PRIMARY KEY CHECK(id=1),manifest TEXT,"
                           "started TEXT,version TEXT,point TEXT,stopped TEXT)")
                db.execute("CREATE TABLE IF NOT EXISTS followup(key TEXT PRIMARY KEY,detail TEXT)")
                need(not db.execute("SELECT 1 FROM experiment").fetchone(), "experiment already started; use turn")
                self.ledger.check_holds(db)
                need(not _backup_due(db, m), "missing current acknowledged off-instance backup for the live instance")
                p = db.execute("SELECT * FROM pool").fetchone()
                need(not p["paused"] and (p["soft"], p["hard"]) == tuple(units(m["limits"][k]) for k in
                     ("soft_limit_usd", "hard_limit_usd")) and not any(db.execute("SELECT 1 FROM " + table).fetchone()
                     for table in ("runs", "deliveries", "recovery_ops", "corrections")), "expected fresh experiment ledger")
            need(git(self.checkout, "rev-parse", "HEAD") == m["base"] == git(w.state/"repo.git", "rev-parse", REF)
                 and (self.checkout/"TODO.md").read_bytes() == snapshot, "base or offered working file changed")
            self.control.reconcile()
            self.control.capacity(m["offered"])
            for r in rows(self.store, "--all"):
                need(r["id"] in m["offered"] and r["status"] == "open" and not r.get("assignee") and
                     set(r["metadata"]["sofa"]) == {"schema_version", "source"} and
                     r["labels"] == ["sofa:q-internal-issues"], "expected only untouched offered source issues")
            frozen = self.config/"experiment-TODO.md"
            if not frozen.exists():
                with frozen.open("xb") as f:
                    f.write(snapshot)
            need(frozen.is_file() and not frozen.is_symlink() and frozen.read_bytes() == snapshot,
                 "experiment snapshot differs from the offered bytes")
            imported = [r["id"] for r in import_records(self.store, records)]
            need(imported == m["offered"], "incomplete offer import")
            _records(self.store, m, {"blockers": []})
            with self.ledger.transaction() as db:
                db.execute("INSERT INTO experiment VALUES(1,?,?,?,NULL,NULL)",
                           (encode(m), utcnow().isoformat(), self.version))
            return self._observe()[0]

    def _observe(self, stop=None, since=None, observations=None):
        with self.ledger.transaction() as db:
            row = db.execute("SELECT * FROM experiment WHERE id=1").fetchone()
            need(row and row["version"] == self.version, "missing experiment or changed runtime configuration")
            if row["stopped"]:
                return summarize(read_point(self.path)), {}
            m = json.loads(row["manifest"])
            self._check_live_runtime(m)
            pool = dict(db.execute("SELECT * FROM pool").fetchone())
            pool["spent"], = db.execute("SELECT coalesce(sum(q.cost),0) FROM requests q JOIN runs r ON q.run=r.id "
                                        "WHERE r.period=?", (pool["period"],)).fetchone()
            holds = {r["key"]: json.loads(r["detail"]) for r in db.execute("SELECT * FROM holds")}
            if _backup_due(db, m):
                holds["backup-due"] = "live dispatch requires a recent acknowledged off-instance point"
            point = dict(pool=pool, holds=holds, repeated_checks=_sqlrows(db,
                "SELECT event,revision,directory FROM check_attempts WHERE state='waste' ORDER BY rowid"))
            point.update(manifest=m, started_at=row["started"], operator_stop=stop,
                deliveries=_sqlrows(db, "SELECT item,base,head,evidence FROM deliveries WHERE state='accepted' ORDER BY rowid"),
                prepared_deliveries=_sqlrows(db, "SELECT item,base,head FROM deliveries WHERE state='prepared'"),
                runs=_sqlrows(db, "SELECT id,item,step,state,period,tokens,iterations,ceiling,trace,"
                              "json_extract(pin,'$.head') AS head,json_extract(pin,'$.round') AS round,"
                              "coalesce(json_extract(pin,'$.delivery_key'),json_array(item,step,json_extract(pin,'$.base'),"
                              "json_extract(pin,'$.version'),json_extract(pin,'$.input_version'),"
                              "json_extract(pin,'$.source_version'))) AS repeat_key,"
                              "json_extract(output,'$.verdict') AS verdict FROM runs ORDER BY rowid"),
                requests=_sqlrows(db, "SELECT id,run,state,receipt,input,output,cost,actual FROM requests ORDER BY rowid"),
                corrections=_sqlrows(db, "SELECT item,count(*) AS rounds FROM corrections GROUP BY item"),
                active_event=dict(ev) if (ev := self.ledger.active_event(db)) else None,
                followups=[json.loads(r[0]) for r in db.execute("SELECT detail FROM followup ORDER BY rowid")])
        status = offers(self.store)
        items = _records(self.store, m, status)
        for u in status["upstream"]:
            if u["step"] == "reproduce" and u["item"] not in (observations or {}):
                items[u["item"]]["reason"] = "awaiting revision-bound reproduction evidence"
        observed = utcnow().isoformat()
        old = json.loads(row["point"]) if row["point"] else {}
        gap = seconds(old.get("observed_at", row["started"]), observed)
        # Never credit an interval spanning a dead supervisor or restore with a fresh process clock.
        point["supervised_seconds"] = old.get("supervised_seconds", 0) + (
            min(gap, time.monotonic() - since) if since is not None else 0)
        point.update(items=items, problems=self.control.inspect(), ref=git(self.worker.state/"repo.git", "rev-parse", REF),
                     observed_at=observed, peak_wip=max(old.get("peak_wip", 0), int(bool(point["requests"])
                                                        or any(i["claimed_once"] for i in items.values())),
                                                        sum(i["status"] == "in_progress" for i in items.values())),
                     peak_open_deliveries=max(old.get("peak_open_deliveries", 0),
                                              sum(bool(i["head"]) and i["status"] != "closed" for i in items.values())))
        result = summarize(point)
        with self.ledger.transaction() as db:
            db.execute("UPDATE experiment SET point=?,stopped=? WHERE id=1", (encode(point), result["stopped_at"]))
            if reason := result["stop_reason"]:
                db.execute("INSERT INTO holds VALUES('experiment-finished',?)", (encode({"reason": reason}),))
                self.ledger.event(db, "experiment-stop", reason)
        return result, status

    def observe(self, *, stop=None):
        with exclusive(self.lock):
            return self._observe("operator-stop: " + text(stop, "stop reason") if stop is not None else None)[0]

    def turn(self, *, review=None, observations=None):
        return self._turn(review, observations, time.monotonic())

    def _turn(self, review, observations, since):
        w = self.worker
        with exclusive(self.lock):
            r, _ = self._observe(since=since, observations=observations)
            if r["stopped_at"] or r["holds"] or r["pool_pause"]:
                return r
            since = time.monotonic()
            active = r["outstanding_event"]
            if active:
                with self.ledger.transaction() as db:
                    due, = db.execute("SELECT due FROM recovery_ops WHERE id=?", (active["id"],)).fetchone()
                if due <= time.time():
                    self.control.execute(active["id"])
            else:
                recover_projections(self.ledger, self.store, w.traces)
                tick(self.store)
                self.control.reconcile()
                status = offers(self.store)
                claimed = rows(self.store, "--assignee", w.actor, "--status", "in_progress")
                approved = rows(self.store, "--label", "sofa:q-pull-request", "--status", "open")
                if claimed or approved:
                    task = (claimed or approved)[0]
                    decision = None
                    if task["metadata"]["sofa"]["next_step"] == "review-prepare":
                        if review is None:
                            return dict(r, waiting_for_review_judgement=task["id"])
                        decision = review(task)
                    event = self.control.submit(task["id"], uuid.uuid4().hex, open_review=decision)
                    self.control.execute(event)
                elif status["tasks"]:
                    self.control.claim()
                elif status["upstream"]:
                    self.control.capacity([u["item"] for u in status["upstream"]])
                    # The planner claims the first item within a given queue/step. Do not reserve
                    # a turn to discover a missing sensor input. Other queues can still progress.
                    repro = next((u["item"] for u in status["upstream"] if u["step"] == "reproduce"), None)
                    refill(self.ledger, self.store, w.traces, w.gateway, self.planner, select_routes=lambda b: [
                        route for route in b["routes"] if route["provider"] == "strata"], output_cap=w.output_cap,
                        checkout=self.checkout, state=w.state, transport=w.transport, observations=observations,
                        defer_steps={"reproduce"} if repro and repro not in (observations or {}) else ())
            return self._observe(since=since, observations=observations)[0]

    def run(self, *, poll_seconds, review=None, observations=None):
        need(type(poll_seconds) is int and poll_seconds > 0, "expected positive polling interval")
        with exclusive(self.config/"supervisor.lock"):
            since = time.monotonic()
            while True:
                try:
                    result = self._turn(review, observations, since)
                except Busy:
                    raise
                except (Refused, OSError, subprocess.CalledProcessError, ValueError) as exc:
                    self.ledger.hold("experiment-supervisor", dict(error=type(exc).__name__, at=utcnow().isoformat(),
                        reason=str(exc) if isinstance(exc, Refused) else "inspect supervisor error before resuming"))
                    raise
                if result["stopped_at"]:
                    return result
                since = time.monotonic()
                time.sleep(poll_seconds)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("prepare", help="snapshot the real working TODO, never dispatch")
    p.add_argument("--checkout", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    p.add_argument("--inside-container", action="store_true", help="capture directly in the Chufu devcontainer")
    for opt in ("operator", "baseline", "base-check"):
        p.add_argument("--" + opt, type=Path)
    for action in ("report", "export", "followup"):
        p = sub.add_parser(action)
        p.add_argument("ledger", type=Path)
        if action == "followup":
            for opt in ("item", "head", "reference", "actor"):
                p.add_argument("--" + opt, required=True)
            p.add_argument("--kind", choices=["defect", "revert", "checked"], required=True)
    sub.add_parser("replay").add_argument("checkpoint", type=Path)
    a = parser.parse_args()
    if a.action == "prepare":
        data = prepare(a.checkout, a.output, a.operator, a.baseline, a.base_check, inside_container=a.inside_container)
    elif a.action == "replay":
        data = summarize(json.loads(a.checkpoint.read_bytes()))
    else:
        if a.action == "followup":
            followup(a.ledger, a.item, a.head, a.kind, a.reference, a.actor)
        point = read_point(a.ledger)
        data = point if a.action == "export" else summarize(point)
    print(json.dumps(data, indent=2))
    return int(a.action == "prepare" and bool(data["blockers"]))


if __name__ == "__main__":
    raise SystemExit(main())
