"""Opt-in real Beads v1.3.4 conformance, inside the Linux Chufu devcontainer."""

import concurrent.futures
import hashlib
import json
import os
import re
import secrets
import select
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from sofa.beads import Beads
from sofa.intake import import_records, proposals


REVISION = "757a76f0ecff9652e572fd5588a2f8e4abcc7ef9"
CHECKOUT = Path("/workspaces/b-tree")
# Expected source spans and full text, independently pinned to this commit.
FIXTURE = {
    10: (23, "8234ed4900501f50e4dc0709c9c8ab123faacc384d9750176b46b5d841e63b34",
         ["DiskManager / Storage", "P1 \u2014 Large-file scalability (design + implement)"]),
    32: (33, "f7fbc5716cbe2c642f55f80f8e03af488b110c677ff69de9a5d1b03ff646452e",
         ["ObjectManager", "Review Findings"]),
    38: (39, "99928f41e9b1e12ef3c65777eff6b25e2b8829c347ca37b45da670a555f89193",
         ["ObjectManager", "Review Findings"]),
    86: (87, "b091bc30674e7dbd953d84f7fc66c72fe7d77f505af454ab0b325227ad973596",
         ["ObjectManager", "Deep Dive Review (object_manager.cpp/.h)"]),
}


@contextmanager
def serving(repo, token):
    with (repo.parent / "server.log").open("a") as log:
        process = subprocess.Popen(["bd", "--sandbox", "serve", "--auth-token-file", str(token)],
                                   cwd=repo, stdout=subprocess.PIPE, stderr=log, text=True)
        try:
            if not select.select([process.stdout], [], [], 60)[0]:
                raise RuntimeError("timed out waiting for bd serve")
            line = process.stdout.readline()
            match = re.search(r"http://127\.0\.0\.1:\d+", line)
            if not match:
                raise RuntimeError(f"bd serve did not bind: {line}; {(repo.parent / 'server.log').read_text()[-1200:]}")
            yield Beads(match[0], token, repo)
        finally:
            process.terminate()
            process.wait(timeout=30)
            process.stdout.close()


class BeadsConformance(unittest.TestCase):
    def test_interrupted_replay_racing_claims_and_cold_restart(self):
        snapshot = subprocess.check_output(["git", "-C", CHECKOUT, "show", REVISION + ":TODO.md"])
        records = proposals(snapshot, REVISION, FIXTURE)
        ids = [r["id"] for r in records]
        lines = snapshot.decode().splitlines()
        with tempfile.TemporaryDirectory(prefix="sofa-m11-") as tmp:
            root = Path(tmp)
            repo, home, token = root / "work", root / "home", root / "token"
            repo.mkdir()
            home.mkdir()
            token.touch(mode=0o600)
            token.write_text(secrets.token_hex(32))
            with patch.dict(os.environ, HOME=str(home), XDG_CONFIG_HOME=str(home / ".config"),
                            DO_NOT_TRACK="1", BD_NON_INTERACTIVE="1"):
                def run(*args):
                    return subprocess.run(args, cwd=repo, check=True, stdout=subprocess.DEVNULL)

                def import_cli(endpoint, *selection):
                    command = [sys.executable, "-m", "sofa.intake", "--checkout", str(CHECKOUT),
                               "--base", REVISION, "--workspace", str(repo), "--endpoint", endpoint,
                               "--token-file", str(token), *selection]
                    return [json.loads(l) for l in subprocess.check_output(command, text=True).splitlines()]

                run("git", "init", "-q")
                run("git", "config", "user.name", "Sofa conformance")
                run("git", "config", "user.email", "sofa@localhost")
                run("bd", "--sandbox", "init", "--proxied-server", "--non-interactive", "--skip-hooks",
                    "--skip-agents", "-p", "sofa")
                try:
                    run("bd", "config", "set", "types.custom", "gate")
                    with serving(repo, token) as store:
                        # Kill the importer after two committed inserts, without a checkpoint or orderly exit.
                        script = ("import os,sys,json; from sofa.beads import Beads; "
                                  "from sofa.intake import import_records; "
                                  "it=import_records(Beads(*sys.argv[1:]),json.load(sys.stdin)); "
                                  "next(it); next(it); os._exit(73)")
                        endpoint = store.endpoint.removesuffix("/v0/beads/")
                        result = subprocess.run([sys.executable, "-c", script, endpoint, str(token), str(repo)],
                                                input=json.dumps(records), text=True)
                        self.assertEqual(result.returncode, 73)
                        self.assertEqual({r["id"] for r in store.request("GET", "issues")["items"]}, set(ids[:2]))
                        resumed = list(import_records(store, records))
                        self.assertEqual([r["outcome"] for r in resumed], ["reused"] * 2 + ["created"] * 2)
                        # Run the public CLI against the same committed source, not just the helper.
                        selection = [v for start in FIXTURE for v in ("--line", str(start))]
                        for _ in range(2):
                            self.assertEqual(import_cli(endpoint, *selection),
                                             [{"id": i, "outcome": "reused"} for i in ids])
                            self.assertEqual({r["id"] for r in store.request("GET", "issues")["items"]}, set(ids))
                            for id_, (start, (end, sha, headings)) in zip(ids, FIXTURE.items()):
                                item = store.issue(id_)
                                source = item["metadata"]["sofa"]["source"]
                                self.assertEqual(item["description"], "\n".join(lines[start-1:end]))
                                self.assertEqual(hashlib.sha256(item["description"].encode()).hexdigest(), sha)
                                self.assertEqual(source["heading"], [lines[0][2:], *headings])
                                self.assertEqual((source["line"], source["end_line"], source["revision"]),
                                                 (start, end, REVISION))
                                self.assertEqual(item["labels"], ["sofa:q-internal-issues"])
                                self.assertNotIn("work_class", item["metadata"]["sofa"])
                                self.assertFalse(item.get("assignee") or item.get("dependencies"))
                                self.assertEqual(item["status"], "open")
                            self.assertIsNone(store.claim_next("implementer", "ready-for-implementation"))
                        store.link(ids[3], ids[2], "duplicates")
                        queue = ["sofa:q-ready-for-implementation"]
                        task = store.create(title="Ready fixture", parent_id=ids[0], issue_type="task",
                                            labels=queue)["id"]
                        blocked = store.create(title="Blocked fixture", issue_type="task", labels=queue,
                                               dependencies=[{"target_id": task, "type": "blocks"}])["id"]
                        waiter = store.create(title="Gated fixture", issue_type="task", labels=queue)["id"]
                        gate = store.manual_gate(waiter, "Approve the fixture?")["id"]
                        memory = store.remember("test-memory", "Fixture observation", task, "step-1")
                        self.assertEqual(memory, {"text": "Fixture observation", "source_task": task,
                                                  "source_step_run": "step-1"})
                        barrier = threading.Barrier(2)
                        def race(actor):
                            barrier.wait(timeout=10)
                            return actor, store.claim_next(actor, "ready-for-implementation")
                        with concurrent.futures.ThreadPoolExecutor(2) as pool:
                            winners = [(a, r) for a, r in pool.map(race, ("worker-a", "worker-b")) if r]
                        self.assertEqual(len(winners), 1)
                        owner, claimed = winners[0]
                        self.assertEqual((claimed["id"], claimed["assignee"]), (task, owner))
                    run("bd", "dolt", "stop")
                    with serving(repo, token) as store:
                        self.assertEqual(store.issue(task)["assignee"], owner)
                        self.assertEqual(store.issue(gate)["await_type"], "manual")
                        self.assertEqual(store.issue(gate)["status"], "open")
                        for src, dest, kind in [(task, ids[0], "parent-child"), (blocked, task, "blocks"),
                                                (waiter, gate, "blocks"), (ids[3], ids[2], "duplicates")]:
                            edges = store.request("GET", "dependencies", issue_id=src)["items"]
                            self.assertIn((dest, kind), [(e["depends_on_id"], e["type"]) for e in edges])
                        self.assertEqual(store.recall("test-memory"), memory)
                        self.assertIsNone(store.claim_next("third", "ready-for-implementation"))
                        endpoint = store.endpoint.removesuffix("/v0/beads/")
                        full = import_cli(endpoint, "--all")
                        replay = import_cli(endpoint, "--all")
                        self.assertEqual({r["id"] for r in full if r["outcome"] == "reused"}, set(ids))
                        self.assertGreater(len(full), len(ids))
                        self.assertEqual(len({r["id"] for r in full}), len(full))
                        self.assertEqual(replay, [{"id": r["id"], "outcome": "reused"} for r in full])
                finally:
                    run("bd", "dolt", "stop")
