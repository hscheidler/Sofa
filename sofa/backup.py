"""Cold Chufu recovery points. Call only with private, quiesced experiment state.

The native store lives in instance/beads; instance/state contains the ledger and
credential-free experiment payload. HOME, tokens and client configuration are
provisioned separately. Neither this module nor restore starts a dispatcher.
"""

import hashlib
import json
import os
import re
import shutil
import sqlite3
import stat
import subprocess
import time
import uuid
import zipfile
from contextlib import closing
from pathlib import Path, PurePosixPath

from .ledger import Ledger, Refused, encode


def digest(path):
    with Path(path).open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def publish(ledger, archive, point, transfer):
    """Keep the source stopped until the off-instance receiver acknowledges its re-read digest."""
    header = dict(point=point["id"], timestamp=point["timestamp"], sha256=digest(archive),
                  bytes=Path(archive).stat().st_size)
    key = "backup-publication:" + point["id"]
    ledger.hold(key, {"point": point["id"], "waiting_for_host_sha256": header["sha256"]})
    if transfer(archive, header) != header["sha256"]:
        raise Refused("missing host acknowledgment; publication hold remains")
    with ledger.transaction() as db:
        ledger.event(db, "backup-receipt", encode(header))
    ledger.unhold(key, "verified off-instance receiver")
    return header


def receive_point(stream, private_directory, receipt, policy, *, occupied_bytes):
    """Host side: publish the receipt last. Caller owns the transport and private media ACL."""
    size, sha, point = receipt["bytes"], receipt["sha256"], receipt["point"]
    cap = policy["backup_bytes"]
    if not (type(size) is int and size > 0 and type(cap) is int and cap > 0 and type(occupied_bytes) is int
            and occupied_bytes >= 0 and re.fullmatch("[0-9a-f]{64}", sha) and re.fullmatch("[0-9a-f]{32}", point)):
        raise ValueError("invalid backup header or byte limits")
    if occupied_bytes + size > cap:
        raise Refused("host backup cap; retain previous points and hold admission")
    root = _root(private_directory)
    if any(root.iterdir()):
        raise Refused("expected empty, private receiving directory")
    archive = root / "point.zip"
    left = size
    with archive.open("xb") as f:
        while left:
            chunk = stream.read(min(left, 1024**2))
            if not chunk:
                raise Refused("incomplete recovery point; no publication receipt")
            f.write(chunk)
            left -= len(chunk)
        f.flush()
        os.fsync(f.fileno())
    if digest(archive) != sha:
        raise Refused("host digest mismatch; no publication receipt")
    with zipfile.ZipFile(archive) as z:
        manifest = json.loads(z.read("point.json"))
        if (manifest["format"], manifest["id"], manifest["timestamp"]) != (1, point, receipt["timestamp"]):
            raise Refused("host receipt does not identify this recovery point")
    with (root / "receipt.json").open("x", encoding="utf-8") as f:
        f.write(encode(receipt))
        f.flush()
        os.fsync(f.fileno())
    return sha


def seconds(policy, key):
    match = re.fullmatch(r"([1-9][0-9]*)([smhd])", str(policy[key]))
    if not match:
        raise ValueError(f"invalid {key}")
    return int(match[1]) * {"s": 1, "m": 60, "h": 3600, "d": 86400}[match[2]]


def _bd(repo, *args):
    if not _root(repo / ".beads" / "metadata.json").is_file():
        raise Refused("expected an initialized private workspace; no parent discovery")
    return subprocess.check_output(["bd", "--sandbox", *args], cwd=repo, timeout=120)


def init_store(repo, prefix):
    if not re.fullmatch("[a-z][a-z0-9]{0,31}", prefix):
        raise ValueError("invalid private workspace prefix")
    repo.mkdir(mode=0o700)
    for command in (["git", "init", "-q"], ["git", "config", "user.name", "Sofa recovery"],
                    ["git", "config", "user.email", "recovery@localhost"],
                    ["bd", "--sandbox", "init", "--proxied-server", "--proxied-server-idle-timeout", "0",
                     "--non-interactive", "--skip-hooks", "--skip-agents", "-p", prefix]):
        subprocess.run(command, cwd=repo, stdout=subprocess.DEVNULL, check=True, timeout=120)


def _managed(repo, prefix):
    status = json.loads(_bd(repo, "dolt", "status", "--json"))
    target = json.loads(_bd(repo, "dolt", "show", "--json"))
    if (status.get("mode") != "proxied-server" or not status.get("backend_managed")
            or status.get("root") != str(_root(repo / ".beads" / "dolt"))
            or target.get("host") != "127.0.0.1" or target.get("shared_server") is not False
            or target.get("database") != prefix or target.get("port") != status.get("backend_port")):
        raise Refused("not the expected private managed-local Dolt database")


def _plain(path):
    s = path.lstat()
    if (s.st_mode & 0o7000 or not (stat.S_ISDIR(s.st_mode) or (stat.S_ISREG(s.st_mode) and s.st_nlink == 1))):
        raise Refused(f"linked or unsupported recovery input: {path}")
    return s


def _walk(root):
    # rglob can silently suppress permission errors. An incomplete traversal is not a point.
    for path in sorted(root.iterdir()):
        mode = _plain(path).st_mode
        yield path, mode
        if stat.S_ISDIR(mode):
            yield from _walk(path)


def _root(path):
    path = Path(path).absolute()
    if path.resolve() != path:
        raise Refused("recovery root must not traverse links")
    return path


def _payload(state):
    # Fail rather than silently lose an unfamiliar store (or archive a credential-bearing worker HOME).
    allowed = (r"(?:repo\.git|source\.git|catch\.git|[0-9a-f]{32}|task-[\w-]+|check-build-[\w-]+|"
               r"merge-[\w-]+|correction-[\w-]+\.json|(?:delivery|recovery)\.lock|config|disposable|model-cwd|"
               r"logs|traces|artifacts|origin\.json)")
    _root(state)
    for path, mode in _walk(state):
        name = path.relative_to(state).as_posix()
        if name in {"ledger.db", "ledger.db-shm", "ledger.db-wal", "ledger.db-journal"}:
            continue
        if (not re.fullmatch(allowed, name.split("/")[0]) or "\\" in name
                or name.endswith(("/objects/info/alternates", "/objects/info/http-alternates"))):
            raise Refused("unclassified recovery input: " + name)
        yield path, name, mode


def _ledger_info(path):
    uri = path.as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        if (db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]
                or db.execute("PRAGMA foreign_key_check").fetchone()):
            raise Refused("ledger integrity check failed")
        h = hashlib.sha256()
        for line in db.iterdump():
            h.update(line.encode() + b"\0")
        return {"db": {"logical_sha256": h.hexdigest()},
                "runs": dict(db.execute("SELECT id,state FROM runs")),
                "requests": {r[0]: list(r[1:]) for r in db.execute(
                    "SELECT id,run,state,receipt,input,output,cost FROM requests")}}


def observe(instance):
    """Stable entity evidence for a quiesced point or a separately witnessed high-water mark."""
    instance = _root(instance)
    state = _root(instance / "state")
    records = {}
    for line in _bd(instance / "beads", "export", "--all").splitlines():
        row = json.loads(line)
        key = row["id"] if row["_type"] == "issue" else row["_type"] + ":" + row["key"]
        if key in records:
            raise Refused("ambiguous native export key: " + key)
        records[key] = hashlib.sha256(encode(row).encode()).hexdigest()
    return {"beads": records,
            "files": {name: [stat.S_IMODE(mode), digest(p) if p.is_file() else None]
                      for p, name, mode in _payload(state)}, **_ledger_info(state / "ledger.db")}


def changes(before, later):
    if before.keys() != later.keys():
        raise Refused("incomplete high-water observation")
    return {k: sorted(i for i in before[k].keys() | later[k].keys() if before[k].get(i) != later[k].get(i))
            for k in before}


def _fresh_stage(stage, instance):
    stage = _root(stage)
    if stage.is_relative_to(instance) or instance.is_relative_to(stage):
        raise Refused("staging must be outside the experiment")
    stage.mkdir(mode=0o700)
    return stage


def snapshot(instance, stage, *, prefix):
    """Take a point in new private staging. Caller stops all writers, including human/Beads clients."""
    instance = _root(instance)
    stage = _fresh_stage(stage, instance)
    state, repo = instance / "state", instance / "beads"
    _managed(repo, prefix)
    if json.loads(_bd(repo, "backup", "status", "--json"))["dolt"]["configured"] is not False:
        raise Refused("refusing to change an existing native backup destination")
    before = observe(instance)
    native = stage / "native"
    _bd(repo, "backup", "init", str(native))
    try:
        route = json.loads(_bd(repo, "backup", "status", "--json"))["dolt"]["backup_url"]
        if route != native.as_uri():
            raise Refused("unexpected native backup destination")
        _bd(repo, "backup", "sync")
    finally:
        _bd(repo, "backup", "remove")
    dbfile = stage / "ledger.db"
    dbfile.touch(mode=0o600, exist_ok=False)
    with closing(sqlite3.connect((state / "ledger.db").as_uri() + "?mode=ro", uri=True)) as src, \
            closing(sqlite3.connect(dbfile)) as dst:
        src.backup(dst)
    if _ledger_info(dbfile)["db"] != before["db"]:
        raise Refused("ledger changed during snapshot")
    point_id = uuid.uuid4().hex
    # The copy is already fenced even if the restore crashes immediately after unpacking.
    Ledger(dbfile).hold("restore:" + point_id, {"point": point_id, "reason": "reconcile before dispatch"})
    point = dict(format=1, id=point_id, timestamp=time.time(), instance=str(instance), prefix=prefix,
                 native_url=route, before=before, sealed_db=_ledger_info(dbfile)["db"])
    archive = stage / "point.zip"
    with zipfile.ZipFile(archive, "x", zipfile.ZIP_DEFLATED) as z:
        for path, name, _ in _payload(state):
            z.write(path, "state/" + name)
        z.write(dbfile, "state/ledger.db")
        for path, _ in _walk(native):
            z.write(path, "native/" + path.relative_to(native).as_posix())
        z.writestr("point.json", encode(point))
    if observe(instance) != before:
        raise Refused("state changed during cold snapshot; do not publish this staging area")
    return archive, point


def _unpack(z, stage):
    seen = set()
    for m in z.infolist():
        if m.filename == "point.json":
            continue
        name = m.filename.removesuffix("/")
        p = PurePosixPath(name)
        mode = m.external_attr >> 16
        if (not p.parts or p.parts[0] not in ("state", "native") or len(p.parts) < 2 or ".." in p.parts
                or p.as_posix() != name or "\\" in name or name in seen
                or stat.S_IFMT(mode) != (stat.S_IFDIR if m.is_dir() else stat.S_IFREG)):
            raise Refused("invalid recovery archive member: " + name)
        seen.add(name)
        dest = stage / name
        dest.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
        if m.is_dir():
            dest.mkdir(mode=0o700)
        else:
            with z.open(m) as src, dest.open("xb") as dst:
                shutil.copyfileobj(src, dst)
        dest.chmod(mode & 0o777)


def restore(archive, expected_sha256, instance, stage, policy, *, later=None):
    """Restore once into an absent instance in a fresh namespace. Never grant spending authority."""
    start = time.monotonic()
    target = seconds(policy, "restore_target")
    instance = _root(instance)
    if digest(archive) != expected_sha256:
        raise Refused("host recovery-point digest mismatch")
    if instance.exists():
        raise Refused("restore requires an absent experiment root")
    stage = _fresh_stage(stage, instance)
    with zipfile.ZipFile(archive) as z:
        point = json.loads(z.read("point.json"))
        if point["format"] != 1 or point["instance"] != str(instance) or z.namelist().count("point.json") != 1:
            raise Refused("unexpected recovery layout or logical path")
        _unpack(z, stage)
    sealed = Ledger(stage / "state" / "ledger.db")
    key = "restore:" + point["id"]
    if key not in sealed.holds() or _ledger_info(stage / "state" / "ledger.db")["db"] != point["sealed_db"]:
        raise Refused("invalid sealed ledger")
    instance.mkdir(mode=0o700)
    repo = instance / "beads"
    init_store(repo, point["prefix"])
    _managed(repo, point["prefix"])
    if _bd(repo, "export", "--all").strip():
        raise Refused("freshly initialized restore database is not empty")
    # v1.3.4 requires --force even for its own newly initialized empty database.
    _bd(repo, "backup", "restore", "--force", str(stage / "native"))
    native = json.loads(_bd(repo, "backup", "status", "--json"))["dolt"]
    if native["configured"]:
        # Dolt registers a local backup route on restore. Detach only a verified staging
        # entry on the new instance; never sync to it or delete any backing files.
        if (not point["native_url"].startswith("file:///")
                or native["backup_url"] not in {point["native_url"], (stage / "native").as_uri()}):
            raise Refused("restored native store has an unexpected backup destination")
        _bd(repo, "backup", "remove")
        if json.loads(_bd(repo, "backup", "status", "--json"))["dolt"]["configured"]:
            raise Refused("failed to detach restored native backup destination")
    (stage / "state").rename(instance / "state")
    actual = observe(instance)
    if actual != {**point["before"], "db": point["sealed_db"]}:
        raise Refused("restored state differs from known point; hold remains")
    if later is not None and later["point"] != point["id"]:
        raise Refused("high-water observation is for another point")
    delta = None if later is None else changes(point["before"], later["observed"])
    elapsed = time.monotonic() - start
    result = dict(point=point["id"], verified=True, elapsed_seconds=elapsed, target_seconds=target,
                  target_met=elapsed <= target, later_changes=delta, requires_operator=True)
    ledger = Ledger(instance / "state" / "ledger.db")
    ledger.hold(key, {**result, "reason": "reconcile against independent receipts, work and approvals"})
    if not result["target_met"]:
        raise Refused("restore-time target missed; hold remains")
    return result


def raw_copy(instance, run, kind, data):
    """Register an extra, disposable copy, never a workspace, receipt, original log or check result."""
    if kind not in ("logs", "artifacts") or not re.fullmatch("[0-9a-f]{32}", run):
        raise ValueError("invalid raw copy identity")
    state = _root(Path(instance) / "state")
    ledger = Ledger(_root(state / "ledger.db"))
    item = ledger.get(run)["item"]
    spool = _root(state / "disposable" / kind)
    spool.mkdir(mode=0o700, parents=True, exist_ok=True)
    with ledger.transaction() as db:
        db.execute("CREATE TABLE IF NOT EXISTS raw_copies(kind TEXT,run TEXT,item TEXT,sha TEXT,created REAL,"
                   "PRIMARY KEY(kind,run))")
        with (spool / run).open("xb") as dest:
            dest.write(data)
        db.execute("INSERT INTO raw_copies VALUES(?,?,?,?,?)",
                   (kind, run, item, hashlib.sha256(data).hexdigest(), time.time()))


def retain(instance, policy, *, backup_sizes, last_backup, now=None):
    """Cold sweep of the two dedicated flat spools. Unknown bytes count but cannot authorize deletion.

    Host supplies a complete inventory of its private backup store and the last acknowledged point.
    No backup point or unregistered original is garbage-collected.
    """
    instance = _root(instance)
    ledger = Ledger(_root(instance / "state" / "ledger.db"))
    if any(key.startswith("retention-sweep:") for key in ledger.holds()):
        raise Refused("interrupted retention sweep requires operator reconciliation")
    key = "retention-sweep:" + uuid.uuid4().hex
    ledger.hold(key, "cold inventory in progress")
    try:
        result = _sweep(instance, policy, tuple(backup_sizes), last_backup, time.time() if now is None else now, ledger)
    except Exception as exc:
        ledger.hold(key, {"incomplete_inventory": type(exc).__name__})
        raise
    if result["blocked"]:
        ledger.hold("retention", result["blocked"])
    ledger.unhold(key, "completed cold retention inventory")
    return result


def _sweep(instance, policy, backup_sizes, last_backup, now, ledger):
    state = instance / "state"
    blocked, removed = {}, []
    if any(type(n) is not int or n <= 0 for n in backup_sizes):
        raise ValueError("invalid host backup inventory")
    if seconds(policy, "backup_window") < seconds(policy, "backup_interval"):
        raise ValueError("backup window shorter than interval")
    caps = {k: policy[k + "_bytes"] for k in ("log", "artifact", "backup")}
    if any(type(n) is not int or n <= 0 for n in caps.values()):
        raise ValueError("invalid retention byte caps")
    if not backup_sizes or last_backup is None or not 0 <= now - last_backup <= seconds(policy, "backup_interval"):
        blocked["backup_due"] = "no current acknowledged off-instance point"
    if sum(backup_sizes) > caps["backup"]:
        blocked["backup_bytes"] = sum(backup_sizes)
    protected = {"logs": 0, "artifacts": 0}
    for top in state.iterdir():
        if top.name == "disposable":
            _root(top)
            if not top.is_dir() or any(p.name not in protected for p in top.iterdir()):
                blocked["disposable"] = "unknown spool layout"
        if not (top.name.startswith(("check-build-", "merge-")) or top.name in ("logs", "traces", "artifacts")):
            continue
        top_mode = _plain(top).st_mode
        for path, mode in _walk(top) if stat.S_ISDIR(top_mode) else [(top, top_mode)]:
            if stat.S_ISREG(mode):
                kind = "logs" if top.name in ("logs", "traces") or path.suffix == ".log" else "artifacts"
                protected[kind] += path.stat().st_size
    with ledger.transaction() as db:
        repo = instance / "beads"
        _managed(repo, json.loads(_root(repo / ".beads" / "metadata.json").read_bytes())["dolt_database"])
        for kind, key in (("logs", "log"), ("artifacts", "artifact")):
            cap, age = caps[key], seconds(policy, key + "_retention")
            spool = state / "disposable" / kind
            if spool.resolve() != spool or (spool.exists() and not spool.is_dir()):
                blocked[kind] = "unsafe spool"
                continue
            sizes = {}
            for p in spool.iterdir() if spool.exists() else ():
                s = p.lstat()
                if not stat.S_ISREG(s.st_mode) or s.st_nlink != 1:
                    blocked[kind] = "unknown, linked or non-flat data"
                else:
                    sizes[p.name] = s.st_size
            total = protected[kind] + sum(sizes.values())
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='raw_copies'").fetchone():
                rows = db.execute("SELECT c.*,r.state,r.output,r.report FROM raw_copies c JOIN runs r ON "
                                  "r.id=c.run AND r.item=c.item WHERE c.kind=? ORDER BY c.created,c.run",
                                  (kind,)).fetchall()
                for row in rows:
                    run = row["run"]
                    if run not in sizes or (total <= cap and now - row["created"] < age):
                        continue
                    if row["state"] not in ("done", "failed", "cancelled") or not (row["output"] or row["report"]):
                        continue
                    if db.execute("SELECT 1 FROM runs r WHERE r.item=? AND (r.state NOT IN "
                                  "('done','failed','cancelled') OR EXISTS(SELECT 1 FROM requests q WHERE "
                                  "q.run=r.id AND q.state='pending'))", (row["item"],)).fetchone():
                        continue
                    issue, = json.loads(_bd(repo, "show", "--json", "--", row["item"]))
                    path = spool / run
                    if issue["id"] != row["item"] or issue["status"] != "closed" or digest(path) != row["sha"]:
                        continue
                    path.unlink()
                    total -= sizes[run]
                    removed.append([kind, run])
                    db.execute("DELETE FROM raw_copies WHERE kind=? AND run=?", (kind, run))
                    Ledger.event(db, "retention-discard", encode([kind, run, row["sha"]]))
            if total > cap:
                blocked[kind] = {"remaining_bytes": total, "cap": cap}
    return {"removed": removed, "blocked": blocked}
