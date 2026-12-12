"""Exercise project controller lifecycle with real Store/Dolt in the Linux devcontainer."""

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[2]


class Lifecycle(unittest.TestCase):
    def test_profile_dispatch_drain_and_forced_tree_cancellation(self):
        with tempfile.TemporaryDirectory(prefix="sofa-lifecycle-") as tmp:
            root = Path(tmp)
            home, repo = root/"home", root/"git project"
            home.mkdir()
            repo.mkdir()
            prefix = root/"devtools"
            subprocess.run([sys.executable, SOURCE/"src"/"install"/"install.py", "--prefix", prefix], check=True)
            CLI = prefix/"bin/sofa"
            env = {**os.environ, "HOME": str(home), "XDG_CONFIG_HOME": str(home/".config"), "DO_NOT_TRACK": "1"}
            def run(*args, check=True):
                p = subprocess.run(args, env=env, cwd=repo, capture_output=True, text=True, timeout=200)
                if check:
                    self.assertEqual(p.returncode, 0, (args, p.stderr, p.stdout))
                return p
            def cli(action, *args, **opts):
                return run(CLI, action, repo, *args, **opts)
            def issue(title, *labels):
                return run("bd", "--sandbox", "create", title, "--type", "task", "--silent",
                           *(["--labels", ",".join(labels)] if labels else [])).stdout.strip()
            def show(iid):
                return json.loads(run("bd", "--sandbox", "show", iid, "--json").stdout)[0]
            def wait_for(test):
                deadline = time.monotonic()+45
                while time.monotonic() < deadline:
                    value = test()
                    if value:
                        return value
                    time.sleep(.15)
                self.fail("timed out waiting for workflow state")
            run("git", "init", "-q")
            cli("init")
            try:
                self.assertIn("no project workflow", cli("launch", check=False).stderr)
                missing = json.loads(cli("status", check=False).stdout)
                self.assertFalse(missing["health"]["workflow"]["ok"])
                self.assertIsNone(missing["ready"])
                worker = root/"worker"
                worker.write_text("""#!/usr/bin/python3
import os, subprocess, sys, time
from pathlib import Path
root = Path(sys.argv[1])
iid = os.environ["SOFA_ISSUE_ID"]
if (root/("fail-"+iid)).exists():
    sys.exit(1)
if os.environ["SOFA_STEP"] == "check":
    subprocess.Popen([sys.executable, "-c", "import time,sys; from pathlib import Path; time.sleep(4); Path(sys.argv[1]).touch()", str(root/("child-"+iid))], start_new_session=True)
    (root/("began-"+iid)).touch()
    while not (root/("release-"+iid)).exists():
        time.sleep(.05)
""")
                worker.chmod(0o700)
                profile = repo/".sofa"/"workflow.json"
                step = {"type": "task", "command": [str(worker), str(root)], "timeout_seconds": 100, "next": None}
                profile.write_text(json.dumps({"steps": {"check": dict(step, next="finish"), "finish": step}}))
                (profile.parent/"project.json").write_text(json.dumps(dict(workflow="workflow.json", models={}, skills={})))
                self.assertIn("installed action", cli("launch", check=False).stderr)
                (prefix/"share/sofa/workflows/check.json").write_text(json.dumps({"steps": {"check": step}}))
                del step["command"]
                step["action"] = "check"
                profile.write_text(json.dumps({"steps": {"check": dict(step, next="finish"), "finish": step}}))
                label = "sofa:step:check"
                plain, first = issue("no workflow"), issue("eligible", label)
                blocked = issue("blocked by dependency", label)
                run("bd", "--sandbox", "dep", "add", blocked, plain)
                self.assertEqual(json.loads(cli("status").stdout)["ready"], 1)
                dest = root/"launch logs"
                out, transcripts = dest/"activity.log", dest/"turns"
                link = root/"linked"
                link.symlink_to(root)
                for invalid in (("--step-logs", worker), ("--controller-log", root),
                                ("--step-logs", ""), ("--step-logs", link/"subdir"),
                                ("--step-logs", dest, "--controller-log", dest)):
                    rejected = cli("launch", *invalid, check=False)
                    self.assertNotEqual(rejected.returncode, 0)
                    self.assertTrue(rejected.stderr)
                    self.assertFalse((root/("began-"+first)).exists())
                # The child reports a startup failure but does not exit; launch must reap that PID.
                broken = CLI.with_name("broken")
                shebang, source = CLI.read_text().split("\n", 1)
                broken.write_text(shebang + "\n" + """import sys, os, json, time
if sys.argv[1] == "_controller":
    os.write(int(sys.argv[3]), (json.dumps({"error": "fixture child failure", "pid": os.getpid()})+"\\n").encode())
    time.sleep(120)
""" + source)
                broken.chmod(0o700)
                failed = run(broken, "launch", repo, "-v", check=False)
                self.assertNotEqual(failed.returncode, 0)
                self.assertIn("fixture child failure", failed.stderr)
                started, = [s for s in failed.stderr.splitlines() if "Waiting for controller PID" in s]
                self.assertFalse(Path("/proc", started.split("PID ")[1].split()[0]).exists())
                dest.mkdir()
                out.write_text("previous controller session\n")
                out.chmod(0o600)
                dated = out.with_name(out.name+"."+str(datetime.now(timezone.utc).date()))
                dated.write_text("earlier archive\n")
                def launch(_):
                    p = cli("launch", "--controller-log", os.path.relpath(out, repo),
                            "--step-logs", transcripts, "-v")
                    return json.loads(p.stdout), p.stderr
                with ThreadPoolExecutor(2) as clients:
                    results = list(clients.map(launch, range(2)))
                launches = [r for r, _ in results]
                verbose = next(stderr for r, stderr in results if not r.get("reused"))
                for phase in ("Git project root", "Validating workflow", "Dolt connection", "Store issues",
                              "user/PID namespaces", "Waiting for controller"):
                    self.assertIn(phase, verbose)
                self.assertIn("different log paths", cli("launch", "--controller-log", dest/"other.log",
                                                        check=False).stderr)
                self.assertTrue(json.loads(cli("launch").stdout)["reused"])
                self.assertEqual(len({result["pid"] for result in launches}), 1)
                self.assertEqual(sum(bool(result.get("reused")) for result in launches), 1)
                self.assertEqual(dated.read_text(), "earlier archive\n")
                self.assertEqual(Path(str(dated)+".1").read_text(), "previous controller session\n")
                self.assertEqual(len(list(dest.glob("activity.log.*"))), 2, "reuse must not rotate again")
                header = json.loads(out.read_text().splitlines()[0])
                self.assertEqual(header["event"], "controller.startup")
                self.assertRegex(header["versions"]["sofa"], r"^sha256:[a-f0-9]{64}$")
                for name, cmd in (("dolt", ["dolt", "version"]), ("issues", ["bd", "--version"]),
                                  ("opencode", ["opencode", "--version"]), ("git", ["git", "--version"])):
                    self.assertEqual(header["versions"][name], run(*cmd).stdout.strip())
                self.assertEqual(header["versions"]["linux"], os.uname().release)
                wait_for(lambda: (root/("began-"+first)).exists())
                live = json.loads(cli("status").stdout)
                self.assertEqual((live["log"], live["step_logs"]), (str(out), str(transcripts)))
                self.assertEqual(Path(live["active_steps"][0]["step_log"]).parent, transcripts)
                self.assertIn("step.started", out.read_text())
                self.assertEqual([(s["issue"], s["step"]) for s in live["active_steps"]], [(first, "check")])
                self.assertEqual(live["ready"], 0)
                self.assertGreaterEqual(live["uptime_seconds"], 0)
                drain = subprocess.Popen([CLI, "shutdown", repo], env=env, cwd=root, stdout=subprocess.PIPE)
                try:
                    wait_for(lambda: json.loads(cli("status").stdout)["state"] == "draining")
                    self.assertIsNone(drain.poll())
                    (root/("release-"+first)).touch()
                    drain.communicate(timeout=30)
                    self.assertEqual(drain.returncode, 0)
                finally:
                    if drain.poll() is None:
                        drain.kill()
                        drain.wait()
                self.assertEqual(show(first)["status"], "open")
                self.assertIn("sofa:step:finish", show(first)["labels"])
                self.assertEqual(json.loads(cli("status").stdout)["log"], str(out))
                cli("launch")
                wait_for(lambda: show(first)["status"] == "closed")
                second = issue("interrupt me", label)
                wait_for(lambda: (root/("began-"+second)).exists())
                with subprocess.Popen([CLI, "shutdown", repo], env=env, cwd=root, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, text=True) as draining:
                    try:
                        wait_for(lambda: json.loads(cli("status").stdout)["state"] == "draining")
                        import select
                        self.assertTrue(select.select([draining.stderr], [], [], 5)[0])
                        progress = draining.stderr.readline()
                        self.assertIn(second, progress)
                        self.assertIn("check", progress)
                        draining.send_signal(signal.SIGINT)
                        stdout, _ = draining.communicate(timeout=30)
                        self.assertEqual(json.loads(stdout)["state"], "stopped")
                        self.assertEqual(draining.returncode, 0)
                    finally:
                        if draining.poll() is None:
                            draining.kill()
                interrupted = show(second)
                self.assertEqual(interrupted["status"], "open")
                self.assertIn("sofa:needs-inspection", interrupted["labels"])
                ended = json.loads(cli("status", check=False).stdout)
                self.assertEqual((ended["state"], ended["ready"]), ("stopped", 0))
                self.assertEqual(ended["health"]["interrupted_or_failed"]["issues"], [second])
                time.sleep(4.2)
                self.assertFalse((root/("child-"+second)).exists(), "detached descendant survived forced shutdown")
                self.assertTrue(all(show(i)["status"] == "open" for i in (plain, blocked)))

                third = issue("abandoned by crash", label)
                launched = json.loads(cli("launch").stdout)
                wait_for(lambda: (root/("began-"+third)).exists())
                os.kill(launched["pid"], signal.SIGKILL)
                crashed = json.loads(cli("status", check=False).stdout)
                self.assertEqual(crashed["health"]["queue"]["orphaned_claims"], [third])
                cli("launch")
                self.assertIn("sofa:needs-inspection", show(third)["labels"])
                time.sleep(4.2)
                self.assertFalse((root/("child-"+third)).exists(), "worker outlived crashed controller")

                # Losing a waiting client does not lose the drain. A relaunch joins it before restarting.
                fourth = issue("lost shutdown client", label)
                wait_for(lambda: (root/("began-"+fourth)).exists())
                with subprocess.Popen([CLI, "shutdown", repo], env=env, cwd=root) as draining:
                    wait_for(lambda: json.loads(cli("status", check=False).stdout)["state"] == "draining")
                    draining.kill()
                with subprocess.Popen([CLI, "launch", repo], env=env, cwd=root, stdout=subprocess.PIPE) as launch:
                    (root/("release-"+fourth)).touch()
                    stdout, _ = launch.communicate(timeout=60)
                    self.assertEqual(launch.returncode, 0)
                    self.assertEqual(json.loads(stdout)["state"], "running")
                wait_for(lambda: show(fourth)["status"] == "closed")

                bad = issue("repeated failure")
                (root/("fail-"+bad)).touch()
                run("bd", "--sandbox", "update", bad, "--add-label", label)
                wait_for(lambda: "sofa:needs-inspection" in show(bad).get("labels", []))
                self.assertIn("attempt 3/3", show(bad)["notes"])
                good = issue("unrelated healthy issue", "sofa:step:finish")
                wait_for(lambda: show(good)["status"] == "closed")
            finally:
                cli("shutdown", "--force", check=False)
                run("bd", "--sandbox", "dolt", "stop")


if __name__ == "__main__":
    unittest.main()
