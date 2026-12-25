"""Chufu's metered step ledger. An uncertain request keeps its reservation."""

import argparse
import json
import sqlite3
import threading
import time
import uuid
from contextlib import closing, contextmanager
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path


class Refused(RuntimeError):
    pass


class HardLimit(Refused):
    pass


class CorrectionLimit(Refused):
    pass


def encode(value):
    return json.dumps(value, ensure_ascii=True, sort_keys=True, allow_nan=False, separators=(",", ":"))


def units(usd):
    """Integer pico-dollars. Reject rather than silently round an operator's rate."""
    amount = Decimal(str(usd)) * 10**12
    if not amount.is_finite() or amount != amount.to_integral_value() or not 0 <= amount < 2**62:
        raise ValueError("USD amount outside the ledger's exact precision/range")
    return int(amount)


def identity(route):
    return {key: route[key] for key in ("provider", "model", "version", "options")}


INDEPENDENT = {"define-done", "protect-tests", "verify-done", "verify-quality", "adversarial-review"}
PROJECT_ACTOR = "sofa-project-controller"
MODEL_UNAVAILABLE = "model unavailable before inference: "


def zero_rate(route):
    return route["input_usd_per_token"] == route["output_usd_per_token"] == 0


def classifier_pin(pin):
    routes = pin.get("routes", [])
    if not (pin.get("classifier_slot") and pin.get("claim_actor") == PROJECT_ACTOR and
            pin.get("process") == "internal-intake" and pin.get("step") == "separate-defects" and
            len(routes) == 1 and pin["classifier_slot"] == routes[0]["model"] and zero_rate(routes[0])):
        return False
    r = routes[0]
    return r["provider"] == "strata" or (r["provider"] == "openrouter" and r["model"].endswith(":free")
                                         and bool(r["options"].get("deployment")))


def project_flat_rate_pin(pin):
    """A project-controller-owned attempt the controller may retire without inventing a receipt: a flat-rate
    local route, a fully metered approved planner route, or a classifier pin. Either way the ledger keeps the
    reservation and records unknown usage for a request that was in flight."""
    routes = pin.get("routes", [])
    if not (pin.get("claim_actor") == PROJECT_ACTOR and routes):
        return False
    flat = all(s["provider"] == "strata" and zero_rate(s) for s in routes)
    metered = all(s["provider"] == "strata" and s["input_usd_per_token"] > 0 and s["output_usd_per_token"] > 0
                  for s in routes)
    return flat or metered or classifier_pin(pin)


CONCURRENCY_INDEXES = (
    "CREATE UNIQUE INDEX IF NOT EXISTS active_item ON runs(item) WHERE state NOT IN ('done','failed','cancelled')",
    "CREATE UNIQUE INDEX IF NOT EXISTS active_model ON runs(json_extract(pin,'$.classifier_slot')) "
    "WHERE state NOT IN ('done','failed','cancelled') AND json_extract(pin,'$.classifier_slot') IS NOT NULL",
)


# The one query that names the runs table, its failed/cancelled state vocabulary and the pin's storage.
# It lives here because a schema or state rename must break a ledger test, never a session resume silently.
PRIOR_RUNS_QUERY = ("SELECT id,pin,error_class FROM runs WHERE item=? AND step=? AND id<>? "
                    "AND state IN ('failed','cancelled') ORDER BY rowid DESC LIMIT 8")


def decode_prior_runs(rows):
    """Decoded prior-attempt records from runs rows, newest first.

    A row whose pin does not decode keeps `pin=None`: an undecodable pin names no session, and a resume
    that trusted a half-parsed pin would hand the transport a session id nobody issued.
    """
    records = []
    for row in rows:
        try:
            pin = json.loads(row["pin"])
        except (TypeError, ValueError):
            pin = None
        records.append({"id": row["id"], "error_class": row["error_class"], "pin": pin})
    return records


def prior_runs_of(ledger, item, step, run):
    """Prior attempts of one item/step for a coordinator that knows no table, column, state or pin format.

    The narrow `ledger.prior_runs` method is asked first: that is the seam, so a rename inside this module
    breaks a test instead of stopping a resume without notice. A ledger handed in through its public
    ``transaction`` contract alone still answers through it, keeping the multi-row lookup's one definition
    here rather than at the call site when the caller's ledger predates the narrow method.
    """
    narrow = getattr(ledger, "prior_runs", None)
    if callable(narrow):
        return narrow(item, step, run)
    with ledger.transaction() as db:
        return decode_prior_runs(db.execute(PRIOR_RUNS_QUERY, (item, step, run)).fetchall())


class Ledger:
    @classmethod
    def create(cls, path, soft, hard):
        soft, hard = units(soft), units(hard)
        if not 0 < soft <= hard:
            raise ValueError("invalid Chufu pool limits")
        Path(path).touch(mode=0o600, exist_ok=False)
        ledger = cls(path)
        with ledger.transaction() as db:
            for statement in (
                "CREATE TABLE pool(soft INTEGER,hard INTEGER,period INTEGER,paused TEXT,reset_at INTEGER)",
                "CREATE TABLE runs(id TEXT PRIMARY KEY, item TEXT, family TEXT, step TEXT, pin TEXT,"
                " period INTEGER, ceiling INTEGER, tokens INTEGER, iterations INTEGER, state TEXT,"
                " trace TEXT UNIQUE, output TEXT, report TEXT,"
                " timestamp TEXT DEFAULT CURRENT_TIMESTAMP, error TEXT, error_class TEXT, progress INTEGER)",
                *CONCURRENCY_INDEXES,
                "CREATE TABLE requests(id TEXT PRIMARY KEY,run TEXT REFERENCES runs(id),route TEXT,"
                " max_input INTEGER,max_output INTEGER,state TEXT,receipt TEXT UNIQUE,actual TEXT,"
                " input INTEGER,output INTEGER,cost INTEGER,reported_cost INTEGER)",
                "CREATE TABLE corrections(item TEXT,round_id TEXT,cap INTEGER,PRIMARY KEY(item,round_id))",
                "CREATE TABLE events(at TEXT DEFAULT CURRENT_TIMESTAMP,kind TEXT,detail TEXT)",
            ):
                db.execute(statement)
            db.execute("INSERT INTO pool VALUES(?,?,1,NULL,NULL)", (soft, hard))
        return ledger

    def __init__(self, path):
        # mode=rw: losing the DB never creates an empty pool and fresh spending authority.
        self.uri = Path(path).resolve().as_uri() + "?mode=rw"
        # A connection is reused per thread for the life of this Ledger (see _connection/transaction).
        self.local = threading.local()
        with closing(sqlite3.connect(self.uri, uri=True, isolation_level=None, timeout=30)) as db:
            # WAL lets a reader proceed while a writer holds the lock, so many workers polling the ledger at once
            # (a launch, or a burst of retries) do not collide into 'database is locked'. Best effort: a file on
            # a read-only mount stays usable in its current mode.
            try:
                db.execute("PRAGMA journal_mode=WAL")
            except sqlite3.OperationalError:
                pass
        with self.transaction() as db:
            db.execute("CREATE TABLE IF NOT EXISTS holds(key TEXT PRIMARY KEY,detail TEXT NOT NULL)")
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='runs'").fetchone():
                # Migrate an older ledger from one global active run to one active run per item.
                db.execute("DROP INDEX IF EXISTS slot")
                # Add the runs error and progress columns to an older ledger. The ALTERs append after timestamp,
                # which is why CREATE TABLE keeps error/error_class/progress last, so fresh and migrated ledgers
                # share one layout; the duplicate-column tolerance lets two processes migrate the same file and
                # both open it. progress is INTEGER: the last completed review round on this attempt, NULL when
                # the caller wrote none, so an older ledger stays readable without inventing a value.
                for column, kind in (("error", "TEXT"), ("error_class", "TEXT"), ("progress", "INTEGER")):
                    try:
                        db.execute("ALTER TABLE runs ADD COLUMN " + column + " " + kind)
                    except sqlite3.OperationalError as exc:
                        if "duplicate column" not in str(exc).lower():
                            raise
                for statement in CONCURRENCY_INDEXES:
                    db.execute(statement)
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='requests'").fetchone():
                try:
                    db.execute("ALTER TABLE requests ADD COLUMN reported_cost INTEGER")
                except sqlite3.OperationalError as exc:
                    if "duplicate column" not in str(exc).lower():
                        raise

    def hold(self, key, detail):
        if not key or not detail:
            raise ValueError("hold needs a key and evidence")
        with self.transaction() as db:
            if db.execute("INSERT INTO holds VALUES(?,?) ON CONFLICT(key) DO UPDATE SET detail=excluded.detail "
                          "WHERE detail<>excluded.detail", (key, encode(detail))).rowcount:
                self.event(db, "notify", encode({"hold": key, "detail": detail}))

    def unhold(self, key, actor):
        if not isinstance(actor, str) or not actor.strip():
            raise ValueError("named operator required")
        with self.transaction() as db:
            if db.execute("DELETE FROM holds WHERE key=?", (key,)).rowcount != 1:
                raise Refused("no such hold: " + key)
            self.event(db, "repair", encode({"hold": key, "actor": actor}))

    def holds(self):
        with self.transaction() as db:
            return {r["key"]: json.loads(r["detail"]) for r in db.execute("SELECT * FROM holds")}

    @staticmethod
    def check_holds(db):
        if row := db.execute("SELECT * FROM holds ORDER BY key LIMIT 1").fetchone():
            raise Refused(f"recovery hold {row['key']}: {row['detail']}")

    @staticmethod
    def active_event(db):
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='recovery_ops'").fetchone():
            return db.execute("SELECT id,item,state FROM recovery_ops WHERE state IN "
                              "('submitted','running','backoff')").fetchone()

    def connection(self):
        """One connection per thread, reused for the Ledger's life. SQLite's own BEGIN/COMMIT delimit the
        transaction and a commit is durable, so opening and closing a connection per transaction bought nothing
        and, on a container volume where fsync costs ~0.3s, paid that latency twice (commit + close/checkpoint).
        WAL plus synchronous=NORMAL fsyncs at a checkpoint rather than every commit: crash-consistent, losing
        only the last commits on a power cut, which a metering ledger tolerates."""
        db = getattr(self.local, "db", None)
        if db is None:
            db = sqlite3.connect(self.uri, uri=True, isolation_level=None, timeout=30)
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA synchronous=NORMAL")
            self.local.db = db
        return db

    @contextmanager
    def transaction(self):
        db = self.connection()
        db.execute("BEGIN IMMEDIATE")
        try:
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise

    def close(self):
        """Release this thread's connection (the WAL checkpoints on the last close)."""
        db = getattr(self.local, "db", None)
        if db is not None:
            db.close()
            self.local.db = None

    def __del__(self):
        try:
            self.close()
        except Exception:
            pass

    @staticmethod
    def event(db, kind, detail):
        db.execute("INSERT INTO events(kind,detail) VALUES(?,?)", (kind, detail))

    def admit(self, candidates):
        """Candidates ordered by priority/age. Reserve only the first affordable step."""
        candidates = list(candidates)
        if not candidates:
            return None
        with self.transaction() as db:
            self.check_holds(db)
            p = db.execute("SELECT * FROM pool").fetchone()
            if p["paused"]:
                raise Refused(p["paused"])
            if event := self.active_event(db):
                candidates = [p for p in candidates if p.get("recovery_event") == event["id"]
                              and p["item"] == event["item"] and event["state"] == "running"]
                if not candidates:
                    raise Refused("recovery event owns Chufu slot: " + event["id"])
            active = [json.loads(row[0]) for row in db.execute(
                "SELECT pin FROM runs WHERE state NOT IN ('done','failed','cancelled')")]
            spent, = db.execute("SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run "
                                "WHERE period=?", (p["period"],)).fetchone()
            for pin in candidates:
                ceiling = units(pin["reserve_usd"])
                pooled = "classifier_slot" in pin
                if pooled and (not classifier_pin(pin) or ceiling or pin.get("recovery_event")):
                    raise Refused("invalid project classification slot")
                if any(q.get("item") == pin["item"] for q in active):
                    raise Refused("item already has an active run; reconcile or publish it first")
                if pooled and any(q.get("classifier_slot") == pin["classifier_slot"] and q.get("version") == pin["version"]
                                  for q in active):
                    raise Refused("classification slot occupied; reconcile or publish the active run first")
                if not all(type(pin[k]) is int and pin[k] > 0 for k in ("tokens", "iterations")):
                    raise ValueError("step requires finite positive token and iteration limits")
                if spent + ceiling > p["hard"]:
                    continue
                run = uuid.uuid4().hex
                pin = {**pin, "session": "ses_" + run}
                db.execute("INSERT INTO runs(id,item,family,step,pin,period,ceiling,tokens,iterations,"
                           "state,trace) VALUES(?,?,?,?,?,?,?,?,?,'reserved',?)",
                           (run, pin["item"], pin["family"], pin["step"], encode(pin), p["period"],
                            ceiling, pin["tokens"], pin["iterations"], uuid.uuid4().hex))
                if pin.get("recovery_event"):
                    db.execute("UPDATE recovery_ops SET progress=? WHERE id=?", (time.time(), pin["recovery_event"]))
                if spent + ceiling >= p["soft"]:
                    self.event(db, "soft-limit", run)
                return run
            self._pause(db, "budget-exhausted", None)
        raise HardLimit("budget-exhausted; work remains queued")

    def get(self, run):
        with self.transaction() as db:
            row = db.execute("SELECT * FROM runs WHERE id=?", (run,)).fetchone()
            if row is None:
                raise ValueError("unknown step run")
            return dict(row)

    @staticmethod
    def _pause(db, reason, reset_at):
        db.execute("UPDATE pool SET paused=?,reset_at=?", (reason, reset_at))
        Ledger.event(db, "alarm", reason)

    def clear_unreconciled_pause(self):
        """Boot reconciliation: an unreconciled-request pause with no pending request and no active run is
        stale — the worker that held the request is gone and its claim was already released. Clear it without
        asking the operator, so a forced stop mid-turn does not wedge the next launch."""
        with self.transaction() as db:
            paused, = db.execute("SELECT paused FROM pool").fetchone()
            if paused != "unreconciled provider request":
                return False
            if db.execute("SELECT 1 FROM requests WHERE state='pending'").fetchone():
                return False
            if db.execute("SELECT 1 FROM runs WHERE state NOT IN ('done','failed','cancelled')").fetchone():
                return False
            db.execute("UPDATE pool SET paused=NULL,reset_at=NULL")
            self.event(db, "resume", "boot: stale unreconciled-request pause cleared; no pending request or run")
            return True

    def paused_reason(self):
        with self.transaction() as db:
            row = db.execute("SELECT paused FROM pool").fetchone()
        return (row["paused"] if row else None) or None

    def clear_reconciled_pause(self):
        """A pause is reconciled once no request is pending: every request has a terminal state, so the spend is
        known. Clear it without operator action so a worker that died mid-turn does not hold the whole factory
        until the next relaunch. Unlike the boot variant, this does not require the pool to be idle."""
        with self.transaction() as db:
            row = db.execute("SELECT paused FROM pool").fetchone()
            if not row or row["paused"] != "unreconciled provider request":
                return False
            if db.execute("SELECT 1 FROM requests WHERE state='pending'").fetchone():
                return False
            db.execute("UPDATE pool SET paused=NULL,reset_at=NULL")
            self.event(db, "resume", "reconciled unreconciled-request pause cleared; no pending request")
            return True

    def pause(self, reason, provider_reset_at=None):
        if provider_reset_at is not None and (type(provider_reset_at) is not int or provider_reset_at <= time.time()):
            raise ValueError("invalid provider reset timestamp")
        with self.transaction() as db:
            self._pause(db, reason, provider_reset_at)

    def resume(self, *, operator=None, new_period=False):
        """Operator-only control surface. A health repair does not reset spending."""
        with self.transaction() as db:
            p = db.execute("SELECT * FROM pool").fetchone()
            if not p["paused"]:
                raise Refused("project not paused")
            elapsed = p["reset_at"] is not None and time.time() >= p["reset_at"]
            if not elapsed and not (isinstance(operator, str) and operator.strip()):
                raise Refused("waiting for authorized operator or provider reset")
            pending = db.execute(
                "SELECT requests.run, runs.state FROM requests JOIN runs ON runs.id=requests.run "
                "WHERE requests.state='pending' ORDER BY requests.rowid LIMIT 1").fetchone()
            if pending:
                raise Refused(
                    f"unreconciled pending request on run {pending['run']} "
                    f"(state {pending['state']})")
            active = db.execute(
                "SELECT id,state FROM runs WHERE state NOT IN ('done','failed','cancelled') "
                "ORDER BY rowid LIMIT 1").fetchone()
            if active:
                raise Refused(
                    f"active run {active['id']} (state {active['state']}) "
                    "must be reconciled before resuming")
            db.execute("UPDATE pool SET paused=NULL,reset_at=NULL,period=period+?", (int(elapsed or new_period),))
            self.event(db, "resume", operator or "provider reset")

    def set_budget(self, usd, *, operator=None):
        """Set the project pool budget (soft and hard), returning the updated state.

        A ledger `budget-exhausted` pause is stale once the new hard limit covers settled spend;
        clear it so raising the budget actually unblocks dispatch. Provider, unreconciled-request
        and operator pauses stay intact until lifted by their own authority. The period and
        settled spend are never reset by a budget edit.
        """
        try:
            amount = units(usd)
        except (TypeError, ValueError, ArithmeticError) as exc:
            raise ValueError("budget must be a positive USD amount") from exc
        if amount <= 0:
            raise ValueError("budget must be a positive USD amount")
        with self.transaction() as db:
            p = db.execute("SELECT * FROM pool").fetchone()
            if p is None:
                raise Refused("missing project pool")
            spent, = db.execute("SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run "
                                "WHERE period=?", (p["period"],)).fetchone()
            db.execute("UPDATE pool SET soft=?,hard=?", (amount, amount))
            self.event(db, "budget", encode({"hard_usd": amount / 1e12, "soft_usd": amount / 1e12}))
            resumed = False
            if p["paused"] == "budget-exhausted" and amount > spent:
                db.execute("UPDATE pool SET paused=NULL,reset_at=NULL")
                self.event(db, "resume", str(operator or "budget raised"))
                resumed = True
            paused = None if resumed else p["paused"]
        return {"soft_usd": amount / 1e12, "hard_usd": amount / 1e12,
                "spent_usd": spent / 1e12, "paused": paused, "resumed": resumed}

    def cancel(self, run, reason, *, error=None, error_class=None):
        with self.transaction() as db:
            uncertain = db.execute("SELECT 1 FROM requests WHERE run=? AND state='pending'", (run,)).fetchone()
            if uncertain:
                self._pause(db, "unreconciled provider request", None)
                db.execute("UPDATE runs SET report=?, error=COALESCE(?,error), "
                           "error_class=COALESCE(?,error_class) WHERE id=?", (reason, error, error_class, run))
            elif db.execute("UPDATE runs SET state='failed', report=?, error=COALESCE(?,error), "
                            "error_class=COALESCE(?,error_class) WHERE id=? AND state='reserved'",
                            (reason, error, error_class, run)).rowcount != 1:
                raise Refused("reservation no longer cancellable")
            self.event(db, "failed", reason)
        if uncertain:
            raise Refused("unreconciled provider request; reservation retained")

    def abandon(self, run, reason, *, error=None, error_class=None):
        """Discard a publishing attempt whose projection was never stored, so the item can be re-run.

        A publishing run normally carries a stored projection for the recovery path to replay; one whose
        worker died before projecting has nothing to publish, so it is failed here rather than left
        outstanding and blocking the planner health.
        """
        with self.transaction() as db:
            row = db.execute("SELECT state FROM runs WHERE id=?", (run,)).fetchone()
            if row is None:
                return
            if row["state"] != "publishing":
                raise Refused("cannot abandon: run is not publishing")
            db.execute("UPDATE runs SET state='failed', report=?, error=COALESCE(?,error), "
                       "error_class=COALESCE(?,error_class) WHERE id=?", (reason, error, error_class, run))
            self.event(db, "failed", reason)

    def defer_local_attempt(self, run, error):
        """Keep the slot until the controller can return the claim without charging an issue retry."""
        with self.transaction() as db:
            row = db.execute("SELECT pin FROM runs WHERE id=? AND state='reserved' AND NOT EXISTS "
                             "(SELECT 1 FROM requests WHERE run=? AND state='pending')", (run, run)).fetchone()
            if not row or not project_flat_rate_pin(json.loads(row["pin"])):
                raise Refused("cannot defer an unowned run or one with an outstanding request")
            db.execute("UPDATE runs SET report=? WHERE id=?", (MODEL_UNAVAILABLE + str(error), run))

    def retire_local_attempt(self, run, reason, *, error=None, error_class=None, progress=None):
        """After its worker exits, retire a project-owned flat-rate attempt without inventing a receipt.

        The recorded class classifies the text the row records: the caller's explicit error, else the
        worker's last error line, else the row's earlier error, and only when no evidence exists at all
        'interrupted' (the reason wording is recorded as the failure text, never classified). The
        transcript is read before the write transaction and only when the caller supplied no explicit
        error, so worker-written content can neither block nor abort the retirement. Every recorded
        error, a caller's explicit one included, is bounded at MAX_ERROR_CHARS characters. The optional
        progress records how far the attempt got; None leaves the stored value as it was.
        """
        # Function-local import: sofa.failure imports only the stdlib, so this is not a cycle guard. The
        # deferred lookup keeps the failure contract out of the ledger's import graph and lets a caller (or
        # a test) replace sofa.failure.read_worker_error and have the replacement observed per call.
        from sofa.failure import classify, clean, read_worker_error
        if progress is not None and (type(progress) is not int or progress < 0):
            raise ValueError("invalid run progress")
        explicit = clean(error)
        transcript = None
        # Only an absent explicit error needs the transcript: when the caller supplies one, the row text
        # and the class both derive from it, so the pinned log is never opened and worker-written
        # content cannot even be read on that path.
        if explicit is None:
            with self.transaction() as db:
                row = db.execute("SELECT pin FROM runs WHERE id=?", (run,)).fetchone()
            log = None
            if row is not None:
                try:
                    stored = json.loads(row["pin"])
                except (TypeError, ValueError):
                    stored = {}
                if isinstance(stored, dict):
                    log = stored.get("step_log")
            if isinstance(log, str) and log:
                transcript = read_worker_error(log)
        with self.transaction() as db:
            r = db.execute("SELECT state,pin,error FROM runs WHERE id=?", (run,)).fetchone()
            # Pre-existing and deliberately unguarded, unlike the defensive parse of the pre-read above:
            # the pin is planner-written, so a malformed pin aborts here as it did at base.
            pin = json.loads(r["pin"]) if r else {}
            if not r or not project_flat_rate_pin(pin):
                raise Refused("cannot retire an unowned, priced or publishing attempt")
            if r["state"] != "reserved":
                # A state change between the two transactions is a race, not an ownership error.
                raise Refused("cannot retire: run left the reserved state during retirement")
            pending = db.execute("SELECT id,route FROM requests WHERE run=? AND state='pending'", (run,)).fetchall()
            for q in pending:
                if json.loads(q["route"]) not in pin["routes"]:
                    raise Refused("request differs from the approved local routes")
                db.execute("UPDATE requests SET state='interrupted',cost=0 WHERE id=?", (q["id"],))
                self.event(db, "unknown-usage", encode(dict(run=run, request=q["id"], reason=reason)))
            # Evidence order: caller's explicit error, worker transcript line, earlier row error. The text
            # is chosen first and only then classified, so the persisted (error, error_class) pair always
            # agrees; a retirement with no evidence records the reason wording and stays 'interrupted',
            # because wording is context, not evidence.
            evidence = explicit or transcript or r["error"]
            recorded = clean(evidence)
            failure = recorded or clean(reason) or "interrupted"
            if error_class is None:
                error_class = classify(recorded) if recorded else "interrupted"
            db.execute("UPDATE runs SET state='failed', report=?, error=?, error_class=?, "
                       "progress=COALESCE(?,progress) WHERE id=?",
                       (reason, failure, error_class, progress, run))
            if pending:
                # This run's own pending request just became interrupted/unknown, resolving the uncertainty that
                # caused the pause. Other pending requests belong to live runs still in flight and must not keep
                # the whole factory paused until they finish (one timeout froze every peer until it timed out).
                # A cancelled run that also still has a pending request (report set, not yet retired) keeps the
                # pause until the controller retires it.
                db.execute("UPDATE pool SET paused=NULL WHERE paused='unreconciled provider request' AND reset_at IS NULL "
                           "AND period=(SELECT period FROM runs WHERE id=?) "
                           "AND NOT EXISTS(SELECT 1 FROM requests q JOIN runs r ON r.id=q.run "
                           "WHERE q.state='pending' AND r.report IS NOT NULL)", (run,))
            self.event(db, "interrupted", encode(dict(run=run, reason=reason)))

    def correction(self, item, round_id, limit):
        if not item or not round_id or type(limit) is not int or limit < 0:
            raise ValueError("invalid corrective round or cap")
        with self.transaction() as db:
            cap = db.execute("SELECT cap FROM corrections WHERE item=? LIMIT 1", (item,)).fetchone()
            if cap and cap[0] != limit:
                raise Refused("task correction policy changed")
            if db.execute("SELECT 1 FROM corrections WHERE item=? AND round_id=?", (item, round_id)).fetchone():
                return
            if db.execute("SELECT COUNT(*) FROM corrections WHERE item=?", (item,)).fetchone()[0] >= limit:
                raise CorrectionLimit("task correction limit")
            db.execute("INSERT INTO corrections VALUES(?,?,?)", (item, round_id, limit))

    def record_assistant_turn(self, session, provider, model, usages, *,
                              input_usd_per_token=0, output_usd_per_token=0,
                              item="dashboard-assistant", step="assistant"):
        """Record provider-reported dashboard-assistant usage as settled ledger requests.

        The assistant runs through OpenCode directly rather than the controller gateway, so its
        provider-reported per-step cost and tokens arrive after the fact. Each usage entry is one
        settled request under one completed run for the turn; receipts are idempotent by message id.
        """
        if not isinstance(usages, list):
            raise ValueError("assistant usages must be a list")
        if not isinstance(provider, str) or not provider.strip() or not isinstance(model, str) or not model.strip():
            raise ValueError("assistant usage needs provider and model")
        if not isinstance(session, str) or not session.strip():
            raise ValueError("assistant usage needs a session")
        route = {
            "provider": provider.strip(),
            "model": model.strip(),
            "version": model.strip(),
            "options": {},
            "input_usd_per_token": input_usd_per_token or 0,
            "output_usd_per_token": output_usd_per_token or 0,
            "max_output_tokens": 0,
        }
        actual = encode(identity(route))
        clean = []
        for usage in usages:
            if not isinstance(usage, dict):
                raise ValueError("assistant usage entry must be an object")
            receipt = usage.get("receipt")
            if not isinstance(receipt, str) or not receipt.strip():
                raise ValueError("assistant usage needs a receipt")
            tokens = usage.get("tokens") if isinstance(usage.get("tokens"), dict) else {}
            raw_input, raw_output = tokens.get("input"), tokens.get("output")
            if any(type(v) is not int or v < 0 for v in (raw_input, raw_output)):
                raise ValueError("assistant usage tokens must be nonnegative integers")
            raw_cost = usage.get("cost_usd", 0)
            if isinstance(raw_cost, bool) or not isinstance(raw_cost, (int, float)):
                raise ValueError("assistant usage cost must be a number")
            amount = Decimal(str(raw_cost)) * 10**12
            if not amount.is_finite() or amount < 0 or amount >= 2**62:
                raise ValueError("assistant usage cost outside ledger range")
            cost = int(amount.to_integral_value(rounding=ROUND_HALF_UP))
            clean.append((receipt.strip(), raw_input, raw_output, cost))
        if not clean:
            return []
        with self.transaction() as db:
            pool = db.execute("SELECT period FROM pool LIMIT 1").fetchone()
            if pool is None:
                return []
            pending = []
            for receipt, tokens_in, tokens_out, cost in clean:
                if db.execute("SELECT 1 FROM requests WHERE receipt=?", (receipt,)).fetchone():
                    continue
                pending.append((receipt, tokens_in, tokens_out, cost))
            if not pending:
                return []
            run = "assistant-" + uuid.uuid4().hex
            pin = {"step": step, "item": item, "family": item, "process": "dashboard",
                   "session": session.strip(), "routes": [route]}
            db.execute(
                "INSERT INTO runs(id,item,family,step,pin,period,ceiling,tokens,iterations,state,trace,output)"
                " VALUES(?,?,?,?,?,?,0,0,0,'done',?,?)",
                (run, item, item, step, encode(pin), pool["period"], uuid.uuid4().hex,
                 encode({"assistant_session": session.strip(), "requests": len(pending)})),
            )
            for receipt, tokens_in, tokens_out, cost in pending:
                request = uuid.uuid4().hex
                db.execute(
                    "INSERT INTO requests(id,run,route,max_input,max_output,state,receipt,actual,input,"
                    "output,cost,reported_cost) VALUES(?,?,?,?,?,'settled',?,?,?,?,?,?)",
                    (request, run, encode(route), max(tokens_in, 1), max(tokens_out, 1),
                     receipt, actual, tokens_in, tokens_out, cost, cost),
                )
            return [entry[0] for entry in pending]

    def begin_request(self, run, route, max_input, max_output):
        if type(max_input) is not int or max_input <= 0 or (
                max_output is not None and (type(max_output) is not int or max_output <= 0)):
            raise ValueError("invalid request token bounds")
        with self.transaction() as db:
            self.check_holds(db)
            r = db.execute("SELECT * FROM runs WHERE id=? AND state='reserved'", (run,)).fetchone()
            if r is None or db.execute("SELECT paused FROM pool").fetchone()[0]:
                raise Refused("run not admitted or project paused")
            if route not in json.loads(r["pin"])["routes"]:
                raise Refused("route not pinned")
            # A corrective re-ask is one more prompt in the same run, not a new iteration of the step. The pin's
            # allowance caps those extra prompts; every ordinary request still counts against `iterations`.
            allowance = json.loads(r["pin"]).get("allowance", 0)
            # Options/effort are not a different model for independence purposes. A rerun define-done
            # supersedes an older one: only the newest settled definition of done is the implementer's
            # independence reference, so a task recovered onto the verifier route is not blocked forever
            # by the implementer-model define-done recorded before that recovery.
            latest_define_done = False
            for past in db.execute(
                    "SELECT r.step,q.actual FROM requests q JOIN runs r ON r.id=q.run "
                    "WHERE r.family=? AND q.actual IS NOT NULL ORDER BY q.rowid DESC", (r["family"],)):
                if past["step"] == "define-done":
                    if latest_define_done:
                        continue
                    latest_define_done = True
                other = json.loads(past["actual"])
                if ({past["step"], r["step"]} & INDEPENDENT and "implement" in (past["step"], r["step"])
                        and route["model"] == other["model"]):
                    raise Refused("model independence conflict")
            count, pending, tokens, spent = db.execute(
                "SELECT COUNT(*),COUNT(CASE WHEN state='pending' THEN 1 END),"
                "COALESCE(SUM(input+output),0),COALESCE(SUM(cost),0) FROM requests WHERE run=?", (run,)
            ).fetchone()
            if pending or count >= r["iterations"] + allowance:
                raise Refused("pending request or step iteration limit")
            if max_output is None:
                if not zero_rate(route) or (route["provider"] != "strata" and not classifier_pin(json.loads(r["pin"]))):
                    raise Refused("a priced request requires an explicit output reservation")
                # Reserve the remaining local allowance for reconciliation, not as a generation setting.
                max_output = min(route["max_output_tokens"], r["tokens"] - tokens - max_input)
                if max_output <= 0:
                    raise Refused("request exceeds step reservation")
            worst = (max_input * units(route["input_usd_per_token"]) +
                     max_output * units(route["output_usd_per_token"]))
            refusal = ""
            if (max_input + max_output + tokens > r["tokens"] or worst + spent > r["ceiling"]
                    or max_output > route["max_output_tokens"]):
                refusal = (
                    "request exceeds step reservation or model cap: "
                    f"tokens_used={tokens}, tokens_reserve={r['tokens']}, "
                    f"max_input={max_input}, max_output={max_output}, "
                    f"worst={worst}, ceiling={r['ceiling']}"
                )
                self.event(db, "request-refused", encode({
                    "run": run, "step": r["step"], "max_input": max_input,
                    "max_output": max_output, "tokens_used": tokens,
                    "tokens_reserve": r["tokens"], "worst": worst, "ceiling": r["ceiling"],
                }))
            else:
                request = uuid.uuid4().hex
                db.execute("INSERT INTO requests(id,run,route,max_input,max_output,state) "
                           "VALUES(?,?,?,?,?,'pending')", (request, run, encode(route), max_input, max_output))
                return request
        raise Refused(refusal)

    def not_sent(self, request):
        """Only on definitive pre-inference refusal, never on timeout or ambiguous HTTP failure."""
        with self.transaction() as db:
            if db.execute("UPDATE requests SET state='not-sent' WHERE id=? AND state='pending'",
                          (request,)).rowcount != 1:
                raise Refused("request not pending")

    def settle(self, request, receipt, actual_route, input_tokens, output_tokens, *,
               reported_cost=None):
        if not isinstance(receipt, str) or not receipt.strip() or any(type(n) is not int or n < 0 for n in
                                                                     (input_tokens, output_tokens)):
            raise ValueError("invalid metering receipt")
        actual = encode(identity(actual_route))
        cost = input_tokens * units(actual_route["input_usd_per_token"]) + output_tokens * units(
            actual_route["output_usd_per_token"])
        provider_cost = None
        if reported_cost is not None:
            if isinstance(reported_cost, bool) or not isinstance(reported_cost, (int, float)):
                raise ValueError("invalid reported provider cost")
            amount = Decimal(str(reported_cost)) * 10**12
            if not amount.is_finite() or amount < 0 or amount >= 2**62:
                raise ValueError("invalid reported provider cost")
            provider_cost = int(amount.to_integral_value(rounding=ROUND_HALF_UP))
        evidence = (receipt, actual, input_tokens, output_tokens, cost, provider_cost)
        with self.transaction() as db:
            q = db.execute("SELECT * FROM requests WHERE id=?", (request,)).fetchone()
            if q is None:
                raise Refused("unknown provider request")
            if q["state"] == "settled":
                if tuple(q[k] for k in ("receipt", "actual", "input", "output", "cost",
                                        "reported_cost")) != evidence:
                    raise Refused("conflicting receipt replay")
                return
            if q["state"] != "pending":
                raise Refused("receipt for request that did not run")
            mismatch = (encode(json.loads(q["route"])) != encode(actual_route) or
                        input_tokens > q["max_input"] or output_tokens > q["max_output"])
            db.execute("UPDATE requests SET state='settled',receipt=?,actual=?,input=?,output=?,cost=?,"
                       "reported_cost=? WHERE id=?", (*evidence, request))
            pin = json.loads(db.execute("SELECT pin FROM runs WHERE id=?", (q["run"],)).fetchone()[0])
            if pin.get("recovery_event"):
                db.execute("UPDATE recovery_ops SET progress=? WHERE id=?", (time.time(), pin["recovery_event"]))
            if mismatch:
                self._pause(db, "unexpected identity or usage; output quarantined", None)
                db.execute("UPDATE runs SET state='failed',report='quarantined receipt' WHERE id=?", (q["run"],))
        if mismatch:
            raise Refused("unexpected identity or usage; charged actuals, refused transition")

    def complete(self, run, output):
        value = encode(output)
        with self.transaction() as db:
            r = db.execute("SELECT state,output FROM runs WHERE id=?", (run,)).fetchone()
            if r and r["state"] in ("publishing", "done") and r["output"] == value:
                return
            last = db.execute("SELECT state FROM requests WHERE run=? ORDER BY rowid DESC LIMIT 1",
                              (run,)).fetchone()
            if not r or r["state"] != "reserved" or not last or last[0] != "settled":
                raise Refused("conflicting completion or missing settlement")
            db.execute("UPDATE runs SET state='publishing',output=? WHERE id=?", (value, run))

    def published(self, run):
        with self.transaction() as db:
            if db.execute("UPDATE runs SET state='done' WHERE id=? AND state IN ('publishing','done')",
                          (run,)).rowcount != 1:
                raise Refused("no completion to publish")

    def exhaust_model(self, model, reset_at, reason):
        """Record that a model's daily free budget is spent until reset_at (epoch seconds), across restarts."""
        with self.transaction() as db:
            self.event(db, "model-budget-exhausted", encode({"model": model, "reset_at": reset_at, "reason": reason}))

    def exhausted_until(self, model, now=None):
        """(reset_at, reason) of the newest unexpired exhaustion record for the model, or None."""
        now = time.time() if now is None else now
        with self.transaction() as db:
            rows = db.execute("SELECT detail FROM events WHERE kind='model-budget-exhausted' AND "
                              "at >= datetime(?, 'unixepoch', '-2 days') ORDER BY rowid DESC", (now,)).fetchall()
        for row in rows:
            detail = json.loads(row["detail"])
            if detail["model"] == model and detail["reset_at"] > now:
                return detail["reset_at"], detail["reason"]
        return None

    def hold_model(self, model, until, reason):
        """Make one model unavailable until `until` (epoch seconds), across restarts.

        A step killed mid-request can leave that request occupying the model's single slot at the gateway; the
        next claim must wait rather than send into the busy slot and take a rate-limit refusal. Unlike
        ``exhaust_model`` this is a short, event-driven window, not a spent daily budget.
        """
        with self.transaction() as db:
            self.event(db, "model-held", encode({"model": model, "until": until, "reason": reason}))

    def held_models(self, now=None):
        """{model: (until, reason)} of the newest unexpired hold for each model."""
        now = time.time() if now is None else now
        with self.transaction() as db:
            rows = db.execute("SELECT detail FROM events WHERE kind='model-held' AND "
                              "at >= datetime(?, 'unixepoch', '-2 days') ORDER BY rowid DESC", (now,)).fetchall()
        held = {}
        for row in rows:
            detail = json.loads(row["detail"])
            if detail["model"] not in held and detail["until"] > now:
                held[detail["model"]] = (detail["until"], detail["reason"])
        return held

    def requests_since(self, model, start):
        """Requests sent to the model by runs created at or after start (epoch seconds, UTC).

        This counts only this project's own use. Other keys, projects or tools may spend the same provider budget.
        """
        with self.transaction() as db:
            return db.execute("SELECT COUNT(*) FROM requests r JOIN runs u ON u.id=r.run WHERE r.state<>'not-sent' "
                              "AND json_extract(r.route,'$.model')=? AND u.timestamp >= datetime(?,'unixepoch')",
                              (model, start)).fetchone()[0]

    def usage(self, run):
        with self.transaction() as db:
            return [dict(row) for row in db.execute("SELECT * FROM requests WHERE run=? ORDER BY rowid", (run,))]

    def reserved_with_pending(self):
        """Reserved runs holding at least one pending request, with the pin a liveness check reads.

        A pending request is spend the provider may have charged but Sofa has not settled. The caller decides
        whether the run's worker is still alive; the pin carries the item and family that worker map may key.
        """
        with self.transaction() as db:
            return [dict(row) for row in db.execute(
                "SELECT DISTINCT runs.id, runs.pin, runs.item FROM runs JOIN requests ON requests.run = runs.id "
                "WHERE runs.state='reserved' AND requests.state='pending'")]

    def unsettled_reservations(self):
        """Reserved runs with a pending request: a request was sent but never settled.

        The controller retires these when their worker is gone, so the ledger's unreconciled-request pause
        clears instead of wedging the factory: a delivery step that dies between begin_request and settle
        otherwise leaves its run reserved forever, and ``clear_reconciled_pause`` refuses while it is pending.
        One reader under the older name: ``reserved_with_pending`` is the same read-only query, and the pin it
        returns is what lets the controller tell a live worker from a dead one.
        """
        return self.reserved_with_pending()

    def reserved_liveness(self):
        """Reserved runs with a pending request: step and pending-request age for supervision.

        The age is measured from the run's creation timestamp because requests carry no timestamp of
        their own; it answers how long the reservation has waited without settlement.
        """
        with self.transaction() as db:
            rows = db.execute(
                "SELECT runs.id, runs.item, runs.step, runs.pin, "
                "MAX(0, CAST(strftime('%s','now') AS INTEGER) - "
                "COALESCE(CAST(strftime('%s', runs.timestamp) AS INTEGER), "
                "CAST(strftime('%s','now') AS INTEGER))) AS pending_age_s "
                "FROM runs WHERE runs.state='reserved' AND EXISTS ("
                "SELECT 1 FROM requests WHERE requests.run=runs.id AND requests.state='pending') "
                "ORDER BY runs.rowid").fetchall()
        return [dict(row) for row in rows]

    def prior_runs(self, item, step, run):
        """Prior attempts of one item/step that ended in a model or provider failure, newest first.

        This is the coordinator's session-resume lookup, and the only place that knows the `runs` table,
        its `failed`/`cancelled` state vocabulary and the pin's serialization. Records come back already
        decoded (`id`, `error_class`, `pin`) so the runner names no table or column: a schema or state
        rename here cannot silently stop a resume without a test noticing. A row whose pin does not decode
        carries `pin=None`, because an undecodable pin names no session.
        """
        with self.transaction() as db:
            rows = db.execute(PRIOR_RUNS_QUERY, (item, step, run)).fetchall()
        return decode_prior_runs(rows)

    def remaining(self):
        """(soft_usd, hard_usd) left in the period after settled spend."""
        with self.transaction() as db:
            soft, hard, period = db.execute("SELECT soft,hard,period FROM pool").fetchone()
            spent, = db.execute("SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run "
                                "WHERE period=?", (period,)).fetchone()
        return (soft - spent) / 10**12, (hard - spent) / 10**12


def report(path, run=None):
    from contextlib import closing
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("BEGIN")
        pool = dict(db.execute("SELECT * FROM pool").fetchone())
        pool["spent"], = db.execute("SELECT COALESCE(SUM(cost),0) FROM requests JOIN runs ON runs.id=run "
                                    "WHERE period=?", (pool["period"],)).fetchone()
        columns = {row["name"] for row in db.execute("PRAGMA table_info(runs)")}
        detail = ["id", "item", "step", "state", "trace"]
        detail += [name if name in columns else "NULL AS " + name for name in ("error", "error_class")]
        out = {"project": "chufu", "currency_unit": "pico-USD", "pool": pool,
               "runs": [dict(r) for r in db.execute("SELECT " + ",".join(detail) + " FROM runs ORDER BY rowid")],
               "events": [dict(e) for e in db.execute("SELECT * FROM events ORDER BY rowid")]}
        out["accepted_candidates"] = ([dict(r) for r in db.execute(
            "SELECT item,base,head FROM deliveries WHERE state='accepted' ORDER BY rowid")]
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='deliveries'").fetchone() else [])
        out["accepted_merges"] = len(out["accepted_candidates"])
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='holds'").fetchone():
            out["holds"] = {r["key"]: json.loads(r["detail"]) for r in db.execute("SELECT * FROM holds")}
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='recovery_ops'").fetchone():
            out["recovery_events"] = [dict(row) for row in db.execute("SELECT id,item,state,attempt,due,"
                "progress,result,reason FROM recovery_ops ORDER BY rowid")]
            out["repeated_checks"] = [dict(row) for row in db.execute(
                "SELECT event,revision,directory FROM check_attempts WHERE state='waste' ORDER BY rowid")]
            # A settled request is wasted only if its unsuccessful step was actually repeated.
            out["repeated_model_work"] = [dict(row) for row in db.execute(
                "SELECT r.id,r.item,SUM(q.cost) AS cost,SUM(q.input+q.output) AS tokens "
                "FROM runs r JOIN requests q ON q.run=r.id AND q.state='settled' WHERE r.state='failed' AND "
                "EXISTS (SELECT 1 FROM runs later WHERE later.rowid>r.rowid AND "
                "json_extract(later.pin,'$.delivery_key')=json_extract(r.pin,'$.delivery_key')) GROUP BY r.id")]
        if run is not None:
            row = db.execute("SELECT * FROM runs WHERE id=?", (run,)).fetchone()
            if row is None:
                raise ValueError("unknown step run")
            attempt = dict(row)
            attempt["pin"] = json.loads(attempt["pin"])
            if attempt["output"] is not None:
                attempt["output"] = json.loads(attempt["output"])
            out["attempt"] = attempt
            out["requests"] = [dict(q) for q in db.execute(
                "SELECT * FROM requests WHERE run=? ORDER BY rowid", (run,))]
        return out


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Read-only Chufu budget and step-run evidence; never dispatches")
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--run", help="include this run's pins, request receipts and structured result")
    args = parser.parse_args()
    print(json.dumps(report(args.ledger, args.run), indent=2))
