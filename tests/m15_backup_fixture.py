"""Runs only inside the host launcher's fresh loopback/mount/PID namespaces."""

import json
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import time
import unittest
import zipfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from beads_conformance import serving
from sofa.backup import changes, digest, init_store, observe, publish, raw_copy, restore, retain, snapshot
from sofa.ledger import Ledger, Refused, report


I = Path("/mnt/experiment")
STATE, REPO = I / "state", I / "beads"
TREE = STATE / "task-fixture"
DB = STATE / "ledger.db"
CHECK = STATE / ("check-build-" + "a" * 32) / "report.json"
LIMITS = json.loads(Path("policy.json").read_bytes())
MODEL = dict(provider="fixture", model="offline", version="1", options={}, max_output_tokens=64,
             input_usd_per_token=.000001, output_usd_per_token=.000002)
T = unittest.TestCase()


def cmd(cwd, *args):
    return subprocess.check_output(args, cwd=cwd, text=True).rstrip("\n")


def pin(item, version):
    return dict(item=item, family=item, step="implement", reserve_usd=.01, iterations=3, tokens=1000,
                version=version, workspace=str(TREE), routes=[MODEL])


def token():
    path = Path.home() / "beads-token"
    path.touch(mode=0o600, exist_ok=False)
    path.write_text(secrets.token_hex(32))
    return path


def history():
    return set(cmd(REPO, "bd", "--sandbox", "sql", "--csv", "SELECT commit_hash FROM dolt_log").splitlines()[1:])


def seed():
    I.mkdir(mode=0o700)
    init_store(REPO, "sofa")
    STATE.mkdir(mode=0o700)
    git = lambda p, *args: cmd(p, "git", *args)
    src = Path("seed")
    src.mkdir()
    git(src, "init", "-q")
    (src / "unit").write_text("base\n")
    git(src, "add", "unit")
    git(src, "-c", "user.name=fixture", "-c", "user.email=test@localhost", "commit", "-qm", "base")
    bare = STATE / "repo.git"
    git(STATE, "init", "-q", "--bare", str(bare))
    git(bare, "fetch", "-q", str(src.resolve()), "HEAD:refs/sofa/experiment")
    git(bare, "worktree", "add", "-q", "--detach", str(TREE), "refs/sofa/experiment")
    (TREE / "unit").write_text("staged\n")
    git(TREE, "add", "unit")
    (TREE / "unit").write_text("unfinished\n")
    (TREE / "probe").write_bytes(b"untracked\0fixture")
    (TREE / "probe").chmod(0o700)
    (STATE / "config").mkdir()
    profile = STATE / "config" / "process.mvp.yaml"
    shutil.copyfile("profile.yaml", profile)
    version = digest(profile)
    CHECK.parent.mkdir()
    head = git(TREE, "rev-parse", "HEAD")
    CHECK.write_text(json.dumps({"directory": str(CHECK.parent), "revision": head, "exit": 0}))
    auth = token()
    with serving(REPO, auth) as store:
        closed = store.create(title="Closed case with immutable result", issue_type="task")["id"]
        item = store.create(title="Unfinished private task", issue_type="task",
                            metadata={"sofa": {"workspace": str(TREE), "version": version}})["id"]
        waiting = store.create(title="Open task after a failed step", issue_type="task")["id"]
        gate = store.manual_gate(item, "Accept this revision?")["id"]
        store.native("close", closed, "--reason", "Verified offline")
        store.remember("recovery-fixture", "Preserve context", item, "fixture-1")
    ledger = Ledger.create(DB, .5, 1)
    old = ledger.admit([pin(closed, version)])
    ledger.settle(ledger.begin_request(old, MODEL, 32, 32), "receipt-closed", MODEL, 4, 3)
    ledger.complete(old, {"outcome": "verified", "evidence": str(CHECK)})
    ledger.published(old)
    previous = ledger.admit([pin(waiting, version)])
    ledger.cancel(previous, "fixture stopped before request; task remains open")
    raw_copy(I, previous, "logs", b"prior step on still-open task")
    active = ledger.admit([pin(item, version)])
    ledger.settle(ledger.begin_request(active, MODEL, 32, 32), "receipt-open", MODEL, 7, 5)
    pending = ledger.begin_request(active, MODEL, 32, 32)
    ledger.correction(item, "round-one", 2)
    # Unrelated durable operator hold must survive backup, restore and retention.
    ledger.hold("fixture-maintenance", "independent blocker")
    for kind in ("logs", "artifacts"):
        raw_copy(I, old, kind, b"closed copy")
        raw_copy(I, active, kind, b"open copy")
    commits = sorted(history())
    T.assertTrue(commits)
    with closing(sqlite3.connect(DB)) as writer:
        T.assertEqual(writer.execute("PRAGMA journal_mode=WAL").fetchone(), ("wal",))
        writer.execute("CREATE TABLE fixture_check(run TEXT PRIMARY KEY,tree TEXT,repo TEXT,directory TEXT,seal TEXT)")
        writer.execute("INSERT INTO fixture_check VALUES(?,?,?,?,?)",
                       (active, str(TREE), str(bare), str(CHECK.parent), digest(CHECK)))
        writer.commit()  # No writes in flight, but committed WAL frames are not necessarily checkpointed.
        T.assertGreater(Path(str(DB) + "-wal").stat().st_size, 0)
        archive, point = snapshot(I, Path("snapshot"), prefix="sofa")
    T.assertNotIn("restore:" + point["id"], ledger.holds())
    with zipfile.ZipFile(archive) as z:
        T.assertFalse(any(auth.read_bytes() in z.read(m) for m in z.namelist() if not m.endswith("/")))

    # Do not allow the later actions until the off-instance host has durably acknowledged the point.
    def transfer(path, header):
        print(json.dumps(header), flush=True)
        with path.open("rb") as stream:
            shutil.copyfileobj(stream, sys.stdout.buffer)
        sys.stdout.buffer.flush()
        return sys.stdin.buffer.readline().decode().strip()
    publish(ledger, archive, point, transfer)
    T.assertEqual(set(ledger.holds()), {"fixture-maintenance"})
    ledger.settle(pending, "receipt-after-point", MODEL, 3, 2)
    with serving(REPO, auth) as store:
        store.native("update", item, "--notes", "Observed only after backup")
    (TREE / "unit").write_text("after point\n")
    observed = observe(I)
    delta = changes(point["before"], observed)
    T.assertEqual(delta["beads"], [item])
    T.assertEqual(delta["requests"], [pending])
    T.assertIn("task-fixture/unit", delta["files"])
    later = dict(point=point["id"], observed=observed)
    return later, dict(point=point["id"], closed=closed, item=item, gate=gate,
                                head=head, active=active, old=old, previous=previous, pending=pending, profile=version,
                                auth_sha256=digest(auth), history=commits,
                                mount=os.readlink("/proc/self/ns/mnt"), later_spent=report(DB)["pool"]["spent"],
                                timestamp=point["timestamp"])


def run_restore():
    later = json.loads(Path("later.json").read_bytes())
    src = json.loads(Path("source.json").read_bytes())
    receipt = json.loads(Path("receipt.json").read_bytes())
    T.assertEqual(receipt["point"], src["point"])
    sha = receipt["sha256"]
    archive = Path("point.zip")
    auth = token()
    T.assertNotEqual(src["auth_sha256"], digest(auth))
    T.assertFalse(I.exists())
    with T.assertRaisesRegex(Refused, "digest"):
        restore(archive, "0" * 64, I, "bad-stage", LIMITS)
    T.assertFalse(I.exists())
    with T.assertRaisesRegex(Refused, "logical path"):
        restore(archive, sha, Path("/mnt/wrong-root"), "wrong-path", LIMITS)
    result = restore(archive, sha, I, "restore-stage", LIMITS, later=later)
    ledger = Ledger(DB)
    T.assertEqual(set(ledger.holds()), {"fixture-maintenance", "restore:" + src["point"]})
    with T.assertRaisesRegex(Refused, "absent"):
        restore(archive, sha, I, "occupied-stage", LIMITS)
    T.assertEqual(result["later_changes"]["requests"], [src["pending"]])
    T.assertEqual(result["later_changes"]["beads"], [src["item"]])
    T.assertIn("task-fixture/unit", result["later_changes"]["files"])
    git = lambda *args: cmd(TREE, "git", *args)
    T.assertEqual(git("status", "--short"), "MM unit\n?? probe")
    T.assertEqual(git("show", ":unit"), "staged")
    T.assertEqual((TREE / "unit").read_text(), "unfinished\n")
    T.assertEqual((TREE / "probe").read_bytes(), b"untracked\0fixture")
    T.assertTrue(os.access(TREE / "probe", os.X_OK))
    T.assertEqual(git("rev-parse", "--git-common-dir"), str(STATE / "repo.git"))
    T.assertEqual(git("rev-parse", "refs/sofa/experiment"), src["head"])
    T.assertEqual(json.loads(CHECK.read_bytes()), dict(directory=str(CHECK.parent), revision=src["head"], exit=0))
    T.assertEqual(digest(STATE / "config" / "process.mvp.yaml"), src["profile"])
    with ledger.transaction() as db:
        row, = list(db.execute("SELECT tree,repo,directory,seal FROM fixture_check WHERE run=?", (src["active"],)))
        T.assertEqual(tuple(row), (str(TREE), str(STATE / "repo.git"), str(CHECK.parent), digest(CHECK)))
    T.assertTrue(set(src["history"]) <= history())
    with serving(REPO, auth) as store:
        T.assertEqual(store.issue(src["gate"])["await_type"], "manual")
        T.assertEqual(store.issue(src["gate"])["status"], "open")
        edges = store.request("GET", "dependencies", issue_id=src["item"])["items"]
        T.assertIn((src["gate"], "blocks"), [(e["depends_on_id"], e["type"]) for e in edges])
        T.assertEqual(store.recall("recovery-fixture")["source_task"], src["item"])
    active = report(DB, src["active"])
    T.assertEqual(active["attempt"]["pin"]["version"], src["profile"])
    T.assertEqual(active["attempt"]["state"], "reserved")
    T.assertEqual(active["attempt"]["ceiling"], 10**10)
    T.assertEqual([(r["state"], r["receipt"]) for r in active["requests"]],
                  [("settled", "receipt-open"), ("pending", None)])
    T.assertEqual((active["pool"]["spent"], src["later_spent"]), (27000000, 34000000))
    ledger.unhold("fixture-maintenance", "drill operator: repaired independent fixture fault")
    with T.assertRaisesRegex(Refused, "restore:"):
        Ledger(DB).admit([pin(src["item"], src["profile"])])
    with T.assertRaisesRegex(Refused, "restore:"):
        Ledger(DB).begin_request(src["active"], MODEL, 1, 1)

    age_limits = dict(LIMITS, artifact_retention="1s")
    age = retain(I, age_limits, backup_sizes=[archive.stat().st_size], last_backup=src["timestamp"],
                 now=src["timestamp"] + 60)
    T.assertEqual(age, {"removed": [["artifacts", src["old"]]], "blocked": {}})
    # Shrink finite budgets. Unknown and changed bytes cannot be destroyed to make this green.
    logs = STATE / "disposable" / "logs"
    (logs / "unknown").write_bytes(b"unknown entries survive")
    (logs / "alias").symlink_to(CHECK)
    changed = STATE / "disposable" / "artifacts" / src["old"]
    raw_copy(I, src["old"], "artifacts", b"another disposable copy")
    changed.write_bytes(b"not the registered closed copy")
    limits = dict(LIMITS, log_bytes=1, artifact_bytes=1, backup_bytes=1)
    expired = src["timestamp"] + 2 * 86400
    r = retain(I, limits, backup_sizes=[archive.stat().st_size], last_backup=src["timestamp"], now=expired)
    T.assertEqual(r["removed"], [["logs", src["old"]]])
    T.assertEqual(set(r["blocked"]), {"logs", "artifacts", "backup_due", "backup_bytes"})
    T.assertFalse((logs / src["old"]).exists())
    T.assertTrue((logs / "unknown").exists() and (logs / "alias").is_symlink() and CHECK.is_file())
    T.assertEqual((logs / src["active"]).read_bytes(), b"open copy")
    T.assertEqual((logs / src["previous"]).read_bytes(), b"prior step on still-open task")
    T.assertEqual(changed.read_bytes(), b"not the registered closed copy")
    T.assertEqual(report(DB, src["old"])["attempt"]["output"]["outcome"], "verified")
    T.assertEqual(report(DB)["pool"]["spent"], active["pool"]["spent"])
    T.assertEqual(set(Ledger(DB).holds()), {"retention", "restore:" + src["point"]})
    T.assertEqual(digest(archive), sha)
    return dict(**result, bytes=archive.stat().st_size, restored_spent=active["pool"]["spent"],
                reserve=active["attempt"]["ceiling"], later_spent=src["later_spent"], retention=r, expired=age,
                different_credential=True, fresh_instance=True, dolt_commits=len(src["history"]), holds=list(ledger.holds()),
                mount=os.readlink("/proc/self/ns/mnt"))


if __name__ == "__main__":
    try:
        if sys.argv[1] == "source":
            later, evidence = seed()
            print(json.dumps(dict(later=later, source=evidence)))
        elif sys.argv[1] == "restore":
            print(json.dumps(run_restore()))
        else:
            receipt = json.loads(Path("receipt.json").read_bytes())
            def delayed_init(*args):
                time.sleep(1.1)
                init_store(*args)
            with patch("sofa.backup.init_store", side_effect=delayed_init), T.assertRaisesRegex(Refused, "target missed"):
                restore(Path("point.zip"), receipt["sha256"], I, "late-stage", dict(LIMITS, restore_target="1s"))
            hold = Ledger(DB).holds()["restore:" + receipt["point"]]
            T.assertIsNone(hold["later_changes"])
            T.assertFalse(hold["target_met"])
            print(json.dumps(hold))
    finally:
        if (REPO / ".beads" / "metadata.json").is_file():
            subprocess.run(["bd", "--sandbox", "dolt", "stop"], cwd=REPO, stdout=subprocess.DEVNULL, check=True)
