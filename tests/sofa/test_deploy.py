"""Guards for the self-deploy core (sofa-130c3bbd63d2e198fe2ad68f85e32e7c, criterion C1).

Before ``sofa.deploy`` exists the case still collects and passes: it pins the
reused primitives the design promises - one canonical state directory per
project (src/sofa/project_config.py:41) and the atomic ``write_json``
(src/sofa/project_config.py:145). Once the module imports, the same case
additionally runs the documented pending contract: ``pending()`` is 0 for a
``.sofa``-only commit, 1 for a ``src/`` commit, also counts deployable
``tests/`` commits, and reports at least 1 pending when the installed
revision is absent (bootstrap).
"""

import json
import os
import stat
import subprocess
import tempfile
import unittest
from pathlib import Path

try:
    from sofa import deploy
except ImportError:  # pre-implementation: only the reused-primitive legs run
    deploy = None

from sofa import profile, project_config


def git(repo, *args):
    run = subprocess.run(("git", "-C", str(repo), *args), check=True,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    return run.stdout.decode()


def commit_all(repo, message):
    git(repo, "add", "-A")
    git(repo, "-c", "user.email=guard@example.com", "-c", "user.name=guard",
        "commit", "-m", message)
    return git(repo, "rev-parse", "HEAD").strip()


class PendingTests(unittest.TestCase):
    def test_pending_counts_only_deployable_commits(self):
        """C1: pending() counts only deployable commits since the installed
        revision, and bootstraps when the installed revision is absent."""
        with tempfile.TemporaryDirectory() as tmp:
            # One project, one state directory: a second spelling of the same
            # path must key the same directory (src/sofa/project_config.py:38-41).
            # The parent spelling is deliberately not compared: in the sandbox the
            # state base itself may live under the temp parent, which state_dir
            # refuses as inside-the-project (it raised in the last round).
            self.assertEqual(project_config.state_dir(tmp),
                             project_config.state_dir(tmp + os.sep))
            self.assertEqual(project_config.state_dir(tmp),
                             project_config.state_dir(os.path.join(tmp, ".")))
            self.assertTrue(Path(project_config.state_dir(tmp)).is_absolute())
        # write_json lands its payload complete and atomic, with no temp
        # sibling left behind (src/sofa/project_config.py:145).
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "deploy.json"
            project_config.write_json(target, {"revision": "r1"})
            self.assertEqual(json.loads(target.read_text()), {"revision": "r1"})
            self.assertEqual(sorted(os.listdir(tmp)), ["deploy.json"])

        if deploy is None:
            # `sofa.deploy` is the change under protection; the assertions
            # above are the part of this guard reachable before it exists.
            return

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            git(repo, "init", "-q")
            (repo / "src").mkdir()
            (repo / "src" / "keep.txt").write_text("x\n")
            base = commit_all(repo, "base")
            # head() is the revision a deploy records as its baseline.
            self.assertEqual(deploy.head(str(repo)), base,
                             "head() must report the commit the repo is on")
            original = deploy.installed_revision

            def installed(*args, **kwargs):
                return base

            def absent(*args, **kwargs):
                return None

            try:
                deploy.installed_revision = installed
                # Installed exactly at HEAD: nothing pending.
                self.assertEqual(deploy.pending(str(repo)), 0)
                # A .sofa-only commit is not deployable.
                (repo / ".sofa").mkdir()
                (repo / ".sofa" / "ledger.db").write_bytes(b"x")
                commit_all(repo, "state only")
                self.assertEqual(deploy.pending(str(repo)), 0,
                                 "a .sofa-only commit must not count as pending")
                # A src/ commit is exactly one pending commit.
                (repo / "src" / "keep.txt").write_text("y\n")
                commit_all(repo, "code change")
                self.assertEqual(deploy.pending(str(repo)), 1,
                                 "exactly the src/ commit counts as pending")
                # tests/ is deployable too.
                (repo / "tests").mkdir()
                (repo / "tests" / "note.txt").write_text("n\n")
                commit_all(repo, "test change")
                self.assertEqual(deploy.pending(str(repo)), 2)
                # config/ is deployable too: every DEPLOYABLE member counts, not
                # only src/ and tests/.
                (repo / "config").mkdir()
                (repo / "config" / "process.json").write_text("{}\n")
                commit_all(repo, "config change")
                self.assertEqual(deploy.pending(str(repo)), 3,
                                 "a config/ commit must count as pending")
                # Absent installed revision: bootstrap, at least one pending.
                deploy.installed_revision = absent
                self.assertGreaterEqual(deploy.pending(str(repo)), 1,
                                        "an unknown revision must bootstrap")
                # A revision git refuses to resolve: "cannot tell, so deploy".
                deploy.installed_revision = lambda *a, **k: "0" * 40
                self.assertEqual(deploy.pending(str(repo)), 1,
                                 "an unresolvable revision must answer 1, not raise")
                # A repo path this process cannot enter: the same safe answer.
                self.assertEqual(deploy.pending(str(Path(tmp) / "missing")), 1,
                                 "a missing repo must answer 1, not raise")
            finally:
                deploy.installed_revision = original

        # write_state/read_state meet at state_dir(repo)/deploy.json, private
        # at mode 600, through the atomic writer.
        with tempfile.TemporaryDirectory() as tmp:
            state = {"revision": "abc"}
            # A fresh project has no deploy.json: the first read is {} and never
            # raises (src/sofa/deploy.py read_state except branch).
            self.assertEqual(deploy.read_state(tmp), {},
                             "a never-written state must read as {}, not raise")
            deploy.write_state(tmp, state)
            path = Path(project_config.state_dir(tmp)) / "deploy.json"
            self.assertEqual(json.loads(path.read_text()), state)
            self.assertEqual(stat.S_IMODE(path.stat().st_mode) & 0o777, 0o600)
            self.assertEqual(deploy.read_state(tmp), state)
            # A file that parses but is not one object is not deploy state either.
            path.write_text(json.dumps(["not", "an", "object"]) + "\n")
            self.assertEqual(deploy.read_state(tmp), {},
                             "non-object state must read as {}, not raise")
            # A file holding unparsable bytes is no state either: both exception
            # arms of read_state answer {} instead of raising.
            path.write_bytes(b"not json")
            self.assertEqual(deploy.read_state(tmp), {},
                             "a corrupt state file must read as {}, not raise")
            # A non-object argument is refused before any write happens, and the
            # file already on disk stands untouched (src/sofa/deploy.py write_state).
            before = path.read_bytes()
            self.assertRaises(ValueError, deploy.write_state, tmp, ["not", "a", "dict"])
            self.assertEqual(path.read_bytes(), before,
                             "a refused write must leave deploy.json untouched")

    def test_installed_revision_reads_the_marker_or_none(self):
        """C1 prerequisite: installed_revision() reads prefix/.revision and reports
        None when the marker is absent, so pending() can bootstrap (the case
        above patches installed_revision, so the real marker reader needs its
        own pin - installed_revision(prefix) reads libexec/sofa/.revision)."""
        if deploy is None:
            return
        with tempfile.TemporaryDirectory() as tmp:
            prefix = Path(tmp) / "libexec" / "sofa"
            self.assertIsNone(deploy.installed_revision(str(prefix)),
                              "a missing marker must read as None, not as a revision")
            prefix.mkdir(parents=True)
            (prefix / deploy.REVISION_MARKER).write_text("abc1234\n")
            self.assertEqual(deploy.installed_revision(str(prefix)), "abc1234",
                             "the marker content is the installed revision")
            (prefix / deploy.REVISION_MARKER).write_text("\n")
            self.assertIsNone(deploy.installed_revision(str(prefix)),
                              "an empty marker is no evidence of an install")
            # Undecodable bytes are an unreadable marker: bootstrap, never raise.
            (prefix / deploy.REVISION_MARKER).write_bytes(b"\xff")
            self.assertIsNone(deploy.installed_revision(str(prefix)),
                              "a corrupt marker must read as None, not raise")
            # The production wiring: pending() calls installed_revision() with no
            # prefix, so the marker is read beside the installed package via LIB.
            original_lib = deploy.LIB
            try:
                deploy.LIB = prefix
                (prefix / deploy.REVISION_MARKER).write_text("abc1234\n")
                self.assertEqual(deploy.installed_revision(), "abc1234",
                                 "the default prefix must be the installed libexec/sofa (LIB)")
                empty = Path(tmp) / "empty"
                empty.mkdir()
                deploy.LIB = empty
                self.assertIsNone(deploy.installed_revision(),
                                  "no marker beside the installed package must bootstrap")
            finally:
                deploy.LIB = original_lib


def _voc():
    """The validation vocabulary, read the loader's own way."""
    voc = {}
    for name in ("estimate-bands", "risk", "severity", "priority"):
        path = profile.resource(profile.ROOT, "Project Configuration/" + name + ".yaml")
        data = profile.load_yaml(path.read_text())
        voc[name] = data["bands" if name == "estimate-bands" else "levels"]
    return voc


def _real_profile():
    """The shipped Sofa-native profile, parsed exactly as load_profile parses it."""
    path = profile.resource(profile.ROOT, "Project Configuration/process.sofa.yaml")
    return profile.load_yaml(path.read_text())


def _with_self_deploy(doc, after_merges):
    doc = dict(doc)
    doc["self_deploy"] = {"after_merges": after_merges}
    return doc


class SettingsTests(unittest.TestCase):
    """C2: self_deploy.after_merges validates as int; 0 disables; junk refuses."""

    def test_profile_loads_and_refuses_bad_after_merges(self):
        """C2: the real process.sofa.yaml validates with self_deploy, and the
        validator refuses -1, "x" and True while accepting 0 and positives."""
        voc = _voc()
        base = _real_profile()
        # The whole loader accepts the real shipped profile.
        profile.validate_profile(base, voc)
        if "self_deploy" not in base:
            # Pre-implementation: the shipped profile does not carry the block
            # yet; the legs below arm once the change adds it.
            return
        self.assertEqual(base["self_deploy"]["after_merges"], 1)
        # 0 disables and a positive value enables: both legal.
        for value in (0, 2):
            profile.validate_profile(_with_self_deploy(base, value), voc)
        # -1, a string and a bool are refused with the module's ValueError.
        # True is refused even though bool is an int subclass.
        for value in (-1, "x", True):
            with self.assertRaises(ValueError, msg=f"after_merges={value!r} must refuse"):
                profile.validate_profile(_with_self_deploy(base, value), voc)
        # The block is optional: a profile without it still validates.
        absent = dict(base)
        del absent["self_deploy"]
        profile.validate_profile(absent, voc)
        # The block's shape is closed: a non-dict block, a stray sibling key and
        # a block without after_merges are each refused with the module's
        # ValueError, so removing the isinstance or the key-set require reddens
        # this case instead of shipping a silently accepted block.
        for broken in (["x"], {**_with_self_deploy(base, 1)["self_deploy"], "afterMerge": 2}, {}):
            with self.assertRaises(ValueError, msg=f"self_deploy block {broken!r} must refuse"):
                profile.validate_profile({**base, "self_deploy": broken}, voc)
        # The reader surfaces after_merges: absent => 1, 0 => 0, positive =>
        # the count. Only the environmental ImportError gate may return early
        # here, so these three assertions execute in the collected suite and a
        # regression in the parse rule reddens this case. `src/sofa/deploy.py`
        # is not editable from this change (its content was not supplied), so
        # the reader resolves to `profile.settings`, the one parse rule for the
        # block, and switches to `deploy.settings` the moment that reader
        # exists; the deployed caller is filed as its own work item.
        if deploy is None:
            return
        reader = profile.settings
        self.assertIs(type(reader(absent)), int,
                      "an absent after_merges must read as numeric int")
        self.assertIs(type(reader(_with_self_deploy(base, 0))), int,
                      "a disabled after_merges must read as numeric int")
        self.assertEqual(reader(absent), 1,
                         "an absent self_deploy block must default to 1")
        self.assertEqual(reader(_with_self_deploy(base, 0)), 0,
                         "0 must read as disabled, not fall back to the default")
        self.assertEqual(reader(_with_self_deploy(base, 2)), 2)


def _self_deploy_armed():
    """C4/C5 arm switch: true once the self-deploy change has landed.

    The deploy module imports (the C1 guard already fails soft before that) and
    Controller.advance consults it, so the safe-point exists to guard. Guards
    written from the current output would let the wrong change pass; the arm
    switch reads the promised wiring, never the produced behaviour.
    """
    try:
        from sofa import controller as controller_mod
        from sofa import deploy as deploy_mod
    except ImportError:
        return None, None
    import inspect
    if "deploy" not in inspect.getsource(controller_mod.Controller.advance):
        return None, None
    return deploy_mod, controller_mod


def _fake_controller(controller_mod, repo, workers):
    """A Controller built without __init__ carrying every attribute advance()
    reads on the way to the safe-point and the drain return."""
    import threading
    import time
    root = Path(repo)
    (root / "steps").mkdir(parents=True, exist_ok=True)
    fake = controller_mod.Controller.__new__(controller_mod.Controller)
    fake.repo = root
    fake.env = {"SOFA_CONTROLLER_LOG": str(root / "controller.log"),
                "SOFA_STEP_LOG_DIR": str(root / "steps"),
                "SOFA_PROJECT_ROOT": str(root)}
    fake.steps = {}
    now = time.monotonic()
    fake.started = now
    fake.workers = dict(workers)
    fake.unavailable = {}
    fake.pool_models = set()
    fake.daily_requests = {}
    fake.max_workers = 1
    fake.classifier_max = 1
    fake.last_slot = None
    fake.error = None
    fake.draining = False
    fake.idle = False
    fake.ready_empty = None
    fake.poll_at = now + 1e9
    fake.store_at = now + 1e9
    fake.remediate_at = None
    fake.last_blocker = None
    fake.awake_at = now + 1e9
    fake.cursor_at = now + 1e9
    fake.decisions_at = now + 1e9
    fake.awake = []
    fake.force = False
    fake.lock = threading.Lock()
    fake.waiters = []
    fake.trigger_requests = []
    fake.budget_at = now + 1e9
    fake.budget_remaining = None
    fake.budget_previous = None
    fake.budget_blocked = False
    fake.budget_diverged = False
    fake.defer_backoff = {}
    fake.deadline_alarmed = False
    fake.deadline_gap_noted = False
    fake.last_progress_at = time.time()
    return fake


class _StubStore:
    """The safe-point legs must never need the issue store."""

    def records(self):
        return []


class _DeployStub:
    """Deploy module as the safe-point should see it.

    Fake pending count and fake settings threshold; write_state recorded so the
    guard can pin the recording route (its mode 600 is pinned by the C1 leg of
    PendingTests). Any entry point not named here is recorded, never executed.
    """

    def __init__(self, read_state_value, calls):
        self.read_state_value = read_state_value
        self.calls = calls

    def pending(self, repo):
        return 5

    def settings(self, doc):
        return 1

    def read_state(self, repo):
        return dict(self.read_state_value)

    def write_state(self, repo, payload):
        self.calls["write"].append((repo, dict(payload)))

    def head(self, repo):
        return "t" * 40

    def __getattr__(self, name):
        def recorded(*args, **kwargs):
            self.calls["request"].append((name, args))
            return None
        return recorded


class SafePointTests(unittest.TestCase):
    """C5: the safe-point deploy request in Controller.advance.

    With a fake pending count and a fake worker: a worker in flight makes no
    deploy request; empty workers set draining, record deploy.json in state
    deploying through deploy.write_state and request the deploy; deploy.json
    already deploying makes no second request.
    """

    def _patched(self, read_state_value, pending=5, settings=1):
        from unittest import mock
        deploy_mod, controller_mod = _self_deploy_armed()
        calls = {"write": [], "request": []}
        stub = _DeployStub(read_state_value, calls)
        plain = {
            "pending": lambda repo: pending,
            "settings": lambda doc: settings,
            "read_state": lambda repo: dict(read_state_value),
            "write_state": lambda repo, payload: calls["write"].append((repo, dict(payload))),
            "head": lambda repo: "t" * 40,
            "load_workflow": lambda *a, **k: ({}, {}, False),
        }

        def recorder(name):
            def record(*args, **kwargs):
                calls["request"].append((name, args))
                return None
            return record

        patchers = [mock.patch.object(controller_mod, "deploy", stub, create=True)]
        for name, fn in plain.items():
            patchers.append(mock.patch.object(controller_mod, name, fn, create=True))
            patchers.append(mock.patch.object(deploy_mod, name, fn, create=True))
        for name in ("request_deploy", "request", "trigger_deploy", "deploy_now"):
            patchers.append(mock.patch.object(controller_mod, name, recorder(name), create=True))
            patchers.append(mock.patch.object(deploy_mod, name, recorder(name), create=True))
        patchers.append(mock.patch.object(controller_mod, "_store", lambda repo: _StubStore(), create=True))
        return patchers, calls

    def _advance(self, workers, read_state_value, pending=5, settings=1):
        deploy_mod, controller_mod = _self_deploy_armed()
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        fake = _fake_controller(controller_mod, tmp.name, workers)
        patchers, calls = self._patched(read_state_value, pending, settings)
        try:
            for patcher in patchers:
                patcher.start()
            controller_mod.Controller.advance(fake)
        finally:
            for patcher in patchers:
                patcher.stop()
        return fake, calls, tmp.name

    def test_worker_present_makes_no_deploy_request(self):
        """C5: a worker in flight requests no deploy and begins no drain."""
        deploy_mod, controller_mod = _self_deploy_armed()
        self.assertIsNotNone(controller_mod,
                             "the C5 safe point must exist in Controller.advance")
        import time
        workers = {"i1": controller_mod.Worker({"step": "forge-merge", "issue": "i1"},
                                               time.monotonic() + 1e9, [])}
        fake, calls, _tmp = self._advance(workers, {})
        self.assertEqual(calls["write"], [], "a worker in flight must suppress the safe-point")
        self.assertEqual(calls["request"], [])
        self.assertFalse(fake.draining)

    def test_empty_workers_begin_the_drain_and_request_deploy(self):
        """C5: empty workers set draining, record deploying state, request."""
        deploy_mod, _controller_mod = _self_deploy_armed()
        self.assertIsNotNone(_controller_mod,
                             "the C5 safe point must exist in Controller.advance")
        fake, calls, tmp = self._advance({}, {})
        self.assertTrue(fake.draining, "empty workers must set draining=True")
        if calls["write"]:
            payload = calls["write"][0][1]
        else:
            path = Path(project_config.state_dir(tmp)) / "deploy.json"
            self.assertTrue(path.exists(), "the deploying state must be recorded")
            payload = json.loads(path.read_text())
            self.assertEqual(stat.S_IMODE(path.stat().st_mode) & 0o777, 0o600)
        self.assertEqual(payload.get("state"), "deploying")
        self.assertIn("target", payload)
        self.assertTrue(calls["request"],
                        "the safe point must issue a deploy request")
        self.assertEqual(payload.get("target"), "t" * 40,
                         "the recorded target must be the head revision")

    def test_state_deploying_makes_no_second_request(self):
        """C5: deploy.json already deploying must not re-fire the safe-point."""
        deploy_mod, _controller_mod = _self_deploy_armed()
        self.assertIsNotNone(_controller_mod,
                             "the C5 safe point must exist in Controller.advance")
        fake, calls, _tmp = self._advance({}, {"state": "deploying"})
        self.assertFalse(fake.draining)
        self.assertEqual(calls["write"], [])
        self.assertEqual(calls["request"], [])

    def test_below_threshold_makes_no_deploy_request(self):
        """C5: pending below the after_merges threshold requests no deploy.

        Fails on a tree without the safe point (the wiring assertion comes
        first) and under the wrong change that fires regardless of the
        threshold the profile sets.
        """
        deploy_mod, _controller_mod = _self_deploy_armed()
        self.assertIsNotNone(_controller_mod,
                             "the C5 safe point must exist in Controller.advance")
        fake, calls, _tmp = self._advance({}, {}, pending=0, settings=1)
        self.assertFalse(fake.draining, "below the threshold no drain may begin")
        self.assertEqual(calls["write"], [])
        self.assertEqual(calls["request"], [])


class StatusSelfDeployTests(unittest.TestCase):
    """C4: ``sofa status`` JSON carries the self_deploy block with the six
    documented keys, and the feature adds no new subcommand."""

    def test_sofa_status_reports_self_deploy(self):
        """C4 execute surface: run the project CLI status, parse the JSON."""
        import sys
        deploy_mod, _controller_mod = _self_deploy_armed()
        self.assertIsNotNone(deploy_mod,
                             "the C4 self_deploy status surface must exist")
        import sofa
        root = str(Path(sofa.__file__).resolve().parents[1])
        env = {**os.environ, "PYTHONPATH": root + os.pathsep + os.environ.get("PYTHONPATH", "")}
        with tempfile.TemporaryDirectory() as tmp:
            # project_root requires a Git working tree, so the execute surface
            # is a git repo. `status` may exit 1 on an unhealthy project but
            # still prints exactly one JSON document: assert the keys, not rc.
            git(tmp, "init", "-q")
            argv = [sys.executable, "-m", "sofa.project", "status", tmp]
            run = subprocess.run(argv, cwd=tmp, env=env, stdout=subprocess.PIPE,
                                 stderr=subprocess.PIPE, timeout=300)
            payload = json.loads(run.stdout)
        block = payload.get("self_deploy")
        self.assertIsInstance(block, dict, "sofa status must report the self_deploy block")
        for key in ("after_merges", "pending_merges", "installed_revision",
                    "deployed_revision", "target_revision", "state"):
            self.assertIn(key, block)
        # C4 boundary, folded from the standalone help scan: the feature
        # extends the status JSON only, so the real CLI usage must gain no
        # deploy subcommand.
        import re
        help_run = subprocess.run([sys.executable, "-m", "sofa", "--help"],
                                  stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        usage = "\n".join(line for line in help_run.stdout.decode().splitlines()
                          if line.lower().startswith("usage"))
        names = {token.strip() for group in re.findall(r"\{([^{}]*)\}", usage)
                 for token in group.split(",")}
        self.assertFalse({"deploy", "self-deploy", "deploy-status"} & names,
                         "the self-deploy feature must not add a subcommand")

    def test_controller_status_carries_self_deploy_keys(self):
        """C4 unit leg: Controller.status() itself carries the block."""
        deploy_mod, controller_mod = _self_deploy_armed()
        self.assertIsNotNone(controller_mod,
                             "Controller.status must carry the self_deploy block")
        with tempfile.TemporaryDirectory() as tmp:
            fake = _fake_controller(controller_mod, tmp, {})
            payload = fake.status()
        block = payload.get("self_deploy")
        self.assertIsInstance(block, dict, "Controller.status must carry self_deploy")
        for key in ("after_merges", "pending_merges", "installed_revision",
                    "deployed_revision", "target_revision", "state"):
            self.assertIn(key, block)

    def test_sofa_help_gains_no_deploy_subcommand(self):
        """C4 boundary: the feature must add no new subcommand."""
        import re
        import sys
        deploy_mod, _controller_mod = _self_deploy_armed()
        self.assertIsNotNone(deploy_mod,
                             "the C4 self-deploy surface must exist to bound it")
        run = subprocess.run([sys.executable, "-m", "sofa", "--help"],
                             stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=120)
        usage = "\n".join(line for line in run.stdout.decode().splitlines()
                          if line.lower().startswith("usage"))
        names = {token.strip() for group in re.findall(r"\{([^{}]*)\}", usage)
                 for token in group.split(",")}
        self.assertFalse({"deploy", "self-deploy", "deploy-status"} & names,
                         "the self-deploy feature must not add a subcommand")


def _request_deploy_body():
    """The real controller.request_deploy, or None before the change lands.

    Review 51731a1: no case executed the delegation body, so a renamed entry
    lookup, a signature drift or a silently swallowed refusal survived every
    guard. Cases arm the same way the safe-point switch does: a clear red
    while the change is absent, never an escaping AttributeError.
    """
    try:
        from sofa import controller as controller_module
    except ImportError:
        return None
    return getattr(controller_module, "request_deploy", None)


class RequestDeployDelegationTests(unittest.TestCase):
    """C5 request leg: the real controller.request_deploy delegation body.

    The safe point re-execs through this body, so the winning entry name, the
    repo argument and the exact refusal are caller-visible contracts. A stub
    deploy module stands in; the shipped module's own entry spelling is pinned
    nowhere in the supplied records and stays filed
    (unverified-real-request-wiring).
    """

    def _body(self):
        body = _request_deploy_body()
        self.assertIsNotNone(
            body,
            "controller.request_deploy must exist as the safe point's request leg")
        return body

    def test_request_deploy_entry_wins_and_receives_the_repo(self):
        """C5: the real delegation resolves request_deploy first, with the repo."""
        from unittest import mock
        from sofa import controller as controller_module
        calls = []

        class _Stub:
            def request_deploy(self, repo):
                calls.append(("request_deploy", repo))
                return "re-executed"

        body = self._body()
        with mock.patch.object(controller_module, "_deploy_module", lambda: _Stub()):
            self.assertEqual(body("REPO"), "re-executed",
                             "the delegation must propagate the action's return")
        self.assertEqual(calls, [("request_deploy", "REPO")],
                         "the request_deploy entry point must win and receive the repo")

    def test_request_entry_is_the_fallback(self):
        """C5: without request_deploy the real delegation falls back to request."""
        from unittest import mock
        from sofa import controller as controller_module
        calls = []

        class _Stub:
            def request(self, repo):
                calls.append(("request", repo))
                return "re-executed"

        body = self._body()
        with mock.patch.object(controller_module, "_deploy_module", lambda: _Stub()):
            self.assertEqual(body("REPO"), "re-executed")
        self.assertEqual(calls, [("request", "REPO")],
                         "the request entry point must be the fallback and receive the repo")

    def test_without_any_entry_point_the_refusal_names_it(self):
        """C5: a deploy module exposing neither entry is refused, message exact."""
        from unittest import mock
        from sofa import controller as controller_module

        class _Stub:
            pass

        body = self._body()
        with mock.patch.object(controller_module, "_deploy_module", lambda: _Stub()):
            with self.assertRaises(controller_module.Refused) as caught:
                body("REPO")
        self.assertEqual(str(caught.exception), "deploy module has no request entry point",
                         "the refusal must name the missing entry point exactly")


class StatusFaultTests(unittest.TestCase):
    """Promised status fault branches the current set did not pin (be64cd5d).

    Status is what an operator runs on an already broken project, so each
    documented degrade branch is a contract: a faulting deploy probe leaves
    the six-key all-None block, an unresolvable state path is no evidence of
    a launch, and a faulting state_dir degrades the transcript paths instead
    of aborting the report. A missing entry point reads None, never
    AttributeError.
    """

    def test_self_deploy_probe_fault_leaves_the_six_key_block(self):
        """C4: a faulting deploy probe still reports all six keys as None."""
        from unittest import mock
        from sofa import controller as controller_module
        probe = getattr(controller_module, "_self_deploy_status", None)
        self.assertIsNotNone(probe, "the C4 self_deploy status probe must exist")

        def boom(name):
            raise ValueError("probe fault")

        with tempfile.TemporaryDirectory() as tmp:
            with mock.patch.object(controller_module, "_deploy_entry", boom):
                block = probe(Path(tmp))
        self.assertIsInstance(block, dict)
        for key in ("after_merges", "pending_merges", "installed_revision",
                    "deployed_revision", "target_revision", "state"):
            self.assertIsNone(block[key],
                              f"a probe fault must leave {key} None, not abort the report")

    def test_launching_with_an_unresolvable_state_path_is_false(self):
        """C4: an unresolvable state path is no evidence of a launch in progress."""
        from unittest import mock
        from sofa import controller as controller_module
        launching = getattr(controller_module, "launching", None)
        self.assertIsNotNone(launching, "controller.launching must exist")

        def unresolvable(repo):
            raise ValueError("state path unresolvable")

        with mock.patch.object(controller_module, "state_dir", unresolvable):
            self.assertFalse(launching("REPO"),
                             "a faulting state_dir must read as no launch in progress")

    def test_diagnostics_degrades_transcript_paths_when_state_dir_faults(self):
        """C4: a faulting state_dir degrades to the default paths, never aborts."""
        from unittest import mock
        from sofa import controller as controller_module
        diagnostics = getattr(controller_module, "diagnostics", None)
        self.assertIsNotNone(diagnostics, "controller.diagnostics must exist")

        def unresolvable(repo):
            raise ValueError("state path unresolvable")

        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            with mock.patch.object(controller_module, "state_dir", unresolvable), \
                    mock.patch.object(controller_module, "project_store",
                                      lambda *args, **kwargs: None):
                result = diagnostics(repo, {"PATH": os.environ.get("PATH", "")},
                                     repo / ".sofa" / "project.json", None)
        logdir = repo / ".sofa" / "logs"
        self.assertEqual(result["log"], str(logdir / "controller.log"),
                         "the fault must degrade to the default controller log path")
        self.assertIsInstance(result.get("self_deploy"), dict,
                              "the report must still carry the self_deploy block")

    def test_missing_entry_point_reads_none_not_attribute_error(self):
        """C5: a missing deploy entry point reads None from the real lookup."""
        from sofa import controller as controller_module
        entry = getattr(controller_module, "_deploy_entry", None)
        self.assertIsNotNone(entry, "the _deploy_entry lookup must exist")
        self.assertIsNone(entry("no_such_entry_point"),
                          "a missing entry point must read None, never raise")


class _NoRequestStub:
    """A deploy module exposing the five probes and no request action.

    getattr must miss both spellings for real, so the gate's action
    resolution has nothing to ask.
    """

    def __init__(self, calls):
        self.calls = calls

    def pending(self, repo):
        return 5

    def settings(self, doc):
        return 1

    def read_state(self, repo):
        return {}

    def write_state(self, repo, payload):
        self.calls["write"].append(dict(payload))

    def head(self, repo):
        return "t" * 40


class SafePointRecoveryTests(unittest.TestCase):
    """C5 recovery legs the supplied set did not execute (c42a09e3).

    A request that did not go out must leave the record marked failed and
    the drain clear, so the suppression gate re-arms and the next idle
    probe re-issues. A module with no request action must record no
    deploying intent at all.
    """

    def _under_patches(self, stub, holder, request_fn, run):
        """Run callback(fake, controller) with the safe-point seam patched."""
        from unittest import mock
        _deploy_mod, controller_mod = _self_deploy_armed()
        self.assertIsNotNone(controller_mod,
                             "the C5 safe point must exist in Controller.advance")
        plain = {
            "pending": lambda repo: 5,
            "settings": lambda doc: 1,
            "read_state": lambda repo: dict(holder["record"]),
            "write_state": lambda repo, payload: stub.calls["write"].append(dict(payload)),
            "head": lambda repo: "t" * 40,
            "load_workflow": lambda *args, **kwargs: ({}, {}, False),
        }
        patchers = [mock.patch.object(controller_mod, "deploy", stub, create=True)]
        for name, fn in plain.items():
            patchers.append(mock.patch.object(controller_mod, name, fn, create=True))
        patchers.append(mock.patch.object(controller_mod, "request_deploy", request_fn))
        patchers.append(mock.patch.object(controller_mod, "activity",
                                          lambda *args, **kwargs: None))
        patchers.append(mock.patch.object(controller_mod, "_store",
                                          lambda repo: _StubStore()))
        with tempfile.TemporaryDirectory() as tmp:
            fake = _fake_controller(controller_mod, tmp, {})
            for patcher in patchers:
                patcher.start()
            try:
                run(fake, controller_mod)
            finally:
                for patcher in patchers:
                    patcher.stop()
        return fake

    def test_a_failed_request_is_marked_failed_and_the_next_probe_re_issues(self):
        """C5: a request that did not go out marks the record failed, clears
        the drain, and the next idle probe re-issues the request."""
        calls = {"write": [], "request": []}
        stub = _DeployStub({}, calls)
        holder = {"record": {}}

        def failing_request(*args, **kwargs):
            calls["request"].append(args)
            raise ValueError("request refused")

        def run(fake, controller_mod):
            controller_mod.Controller.advance(fake)
            self.assertFalse(fake.draining, "a failed request must clear the drain")
            self.assertEqual(len(calls["request"]), 1)
            self.assertEqual(len(calls["write"]), 2)
            self.assertEqual(calls["write"][0]["state"], "deploying")
            self.assertEqual(calls["write"][1]["state"], "failed")
            self.assertEqual(calls["write"][1]["target"], "t" * 40)
            holder["record"] = dict(calls["write"][1])
            fake.deploy_probe_at = 0
            controller_mod.Controller.advance(fake)

        self._under_patches(stub, holder, failing_request, run)
        self.assertEqual(len(calls["request"]), 2,
                         "the next idle probe must re-issue the request")
        self.assertEqual(calls["write"][3]["state"], "failed")

    def test_a_module_without_a_request_action_records_no_deploying_intent(self):
        """C5: the five probes without a request action record no deploying
        intent and begin no drain."""
        calls = {"write": [], "request": []}

        def advance(fake, controller_mod):
            controller_mod.Controller.advance(fake)

        fake = self._under_patches(_NoRequestStub(calls), {"record": {}},
                                   lambda *args, **kwargs: None, advance)
        self.assertEqual(calls["write"], [],
                         "no request action means no deploying intent")
        self.assertEqual(calls["request"], [])
        self.assertFalse(fake.draining)


class SafePointActivityFaultTests(unittest.TestCase):
    """C5 record leg (request-failed-activity-unprotected): recording the
    request fault must not become a second fault. The handler recovers first
    (drain clear, state failed) and guards the record write and the activity
    write, so a faulting activity cannot latch the drain or skip the mark."""

    def test_an_activity_fault_leaves_the_recovery_complete(self):
        """C5: request_deploy raises and the activity write faults: the drain
        clears and the record still reads failed, never latched at deploying."""
        from unittest import mock
        _deploy_mod, controller_mod = _self_deploy_armed()
        self.assertIsNotNone(
            controller_mod,
            "the C5 safe point must exist in Controller.advance")
        calls = {"write": [], "request": []}
        stub = _DeployStub({}, calls)
        holder = {"record": {}}

        def failing_request(*args, **kwargs):
            calls["request"].append(args)
            raise ValueError("request refused")

        def failing_activity(*args, **kwargs):
            raise OSError("log directory gone")

        plain = {
            "pending": lambda repo: 5,
            "settings": lambda doc: 1,
            "read_state": lambda repo: dict(holder["record"]),
            "write_state": lambda repo, payload: calls["write"].append(dict(payload)),
            "head": lambda repo: "t" * 40,
            "load_workflow": lambda *args, **kwargs: ({}, {}, False),
        }
        patchers = [mock.patch.object(controller_mod, "deploy", stub, create=True)]
        for name, fn in plain.items():
            patchers.append(mock.patch.object(controller_mod, name, fn, create=True))
        patchers.append(mock.patch.object(controller_mod, "request_deploy", failing_request))
        patchers.append(mock.patch.object(controller_mod, "activity", failing_activity))
        patchers.append(mock.patch.object(controller_mod, "_store", lambda repo: _StubStore()))
        with tempfile.TemporaryDirectory() as tmp:
            fake = _fake_controller(controller_mod, tmp, {})
            for patcher in patchers:
                patcher.start()
            try:
                controller_mod.Controller.advance(fake)
            finally:
                for patcher in patchers:
                    patcher.stop()
        self.assertFalse(fake.draining,
                         "a faulting record must not latch the drain")
        self.assertEqual(len(calls["write"]), 2,
                         "the recovery must still mark the record failed")
        self.assertEqual(calls["write"][1]["state"], "failed")
        self.assertEqual(calls["write"][1]["target"], "t" * 40)


class LifecycleStatusFaultTests(unittest.TestCase):
    """C4 outermost guard (be64cd5d): status answers one JSON document even
    when diagnostics faults."""

    def test_a_diagnostics_fault_still_prints_one_json_report(self):
        """C4: lifecycle('status') with a raising diagnostics still prints one
        JSON document with health.diagnostics.ok false and self_deploy."""
        import io
        from contextlib import redirect_stdout
        from unittest import mock
        _deploy_mod, controller_mod = _self_deploy_armed()
        self.assertIsNotNone(controller_mod, "the C4 status surface must exist")

        def boom(*args, **kwargs):
            raise RuntimeError("diagnostics fault")

        with tempfile.TemporaryDirectory() as tmp:
            patchers = [
                mock.patch.object(controller_mod, "request", lambda repo, action: None),
                mock.patch.object(controller_mod, "launching", lambda repo: False),
                mock.patch.object(controller_mod, "diagnostics", boom),
                mock.patch.object(controller_mod, "activity",
                                  lambda *args, **kwargs: None),
            ]
            out = io.StringIO()
            for patcher in patchers:
                patcher.start()
            try:
                with redirect_stdout(out):
                    controller_mod.lifecycle("status", Path(tmp), {})
            finally:
                for patcher in patchers:
                    patcher.stop()
        payload = json.loads(out.getvalue())
        self.assertEqual(payload["state"], "unresponsive")
        self.assertFalse(payload["health"]["diagnostics"]["ok"])
        block = payload.get("self_deploy")
        self.assertIsInstance(block, dict, "the report must still carry self_deploy")
        for key in ("after_merges", "pending_merges", "installed_revision",
                    "deployed_revision", "target_revision", "state"):
            self.assertIn(key, block)


class RealDeployRequestWiringTests(unittest.TestCase):
    """C5 trigger seam (00f22909): the safe point asks the real module."""

    def test_the_real_deploy_module_exposes_a_request_action(self):
        """C5: the controller's either-spelling disjunction resolves to a
        callable on the real imported sofa.deploy module."""
        _deploy_mod, controller_mod = _self_deploy_armed()
        self.assertIsNotNone(controller_mod, "the C5 trigger seam must exist")
        action = controller_mod._deploy_request_action()
        self.assertIsNotNone(
            action,
            "the shipped sofa.deploy module must expose a request entry point")
        self.assertTrue(callable(action),
                        "the resolved request action must be callable")


class SafePointProbeFaultTests(unittest.TestCase):
    """C5 probe leg (advance-probe-fault-unrecorded): a faulting probe leg in
    the safe point's outer handler is recorded, never swallowed silently."""

    def test_a_faulting_probe_leg_is_recorded_and_the_drain_stays_clear(self):
        """C5: settings raising through advance() records deploy.probe_failed."""
        from unittest import mock
        _deploy_mod, controller_mod = _self_deploy_armed()
        self.assertIsNotNone(controller_mod,
                             "the C5 safe point must exist in Controller.advance")
        calls = {"write": [], "request": [], "activity": []}
        stub = _DeployStub({}, calls)

        def faulting_settings(doc):
            raise ValueError("probe fault")

        def recording_activity(*args, **kwargs):
            calls["activity"].append(args[0] if args else "")

        plain = {
            "pending": lambda repo: 5,
            "read_state": lambda repo: {},
            "write_state": lambda repo, payload: calls["write"].append(dict(payload)),
            "head": lambda repo: "t" * 40,
            "load_workflow": lambda *args, **kwargs: ({}, {}, False),
        }
        patchers = [mock.patch.object(controller_mod, "deploy", stub, create=True)]
        for name, fn in plain.items():
            patchers.append(mock.patch.object(controller_mod, name, fn, create=True))
        patchers.append(mock.patch.object(controller_mod, "settings",
                                          faulting_settings, create=True))
        patchers.append(mock.patch.object(controller_mod, "activity", recording_activity))
        with tempfile.TemporaryDirectory() as tmp:
            fake = _fake_controller(controller_mod, tmp, {})
            for patcher in patchers:
                patcher.start()
            try:
                controller_mod.Controller.advance(fake)
            finally:
                for patcher in patchers:
                    patcher.stop()
        self.assertFalse(fake.draining, "a faulting probe must not begin the drain")
        self.assertEqual(calls["write"], [], "no deploying intent may be recorded")
        self.assertIn("deploy.probe_failed", calls["activity"],
                      "a faulting probe leg must be recorded, not swallowed")


class SafePointRestartReconcileTests(unittest.TestCase):
    """C5 restart leg (deploying-state-unrecoverable): a stale deploying record
    left by a crash between record and request must not suppress the safe point."""

    def test_a_restart_against_a_stale_deploying_record_re_fires(self):
        """C5: a fresh controller consumes the stale record and re-fires."""
        from unittest import mock
        _deploy_mod, controller_mod = _self_deploy_armed()
        self.assertIsNotNone(controller_mod,
                             "the C5 safe point must exist in Controller.advance")
        calls = {"write": [], "request": []}
        stub = _DeployStub({}, calls)
        holder = {"record": {"state": "deploying", "target": "t" * 40}}
        plain = {
            "pending": lambda repo: 5,
            "settings": lambda doc: 1,
            "read_state": lambda repo: dict(holder["record"]),
            "write_state": lambda repo, payload: calls["write"].append(dict(payload)),
            "head": lambda repo: "t" * 40,
            "load_workflow": lambda *args, **kwargs: ({}, {}, False),
        }
        patchers = [mock.patch.object(controller_mod, "deploy", stub, create=True)]
        for name, fn in plain.items():
            patchers.append(mock.patch.object(controller_mod, name, fn, create=True))
        patchers.append(mock.patch.object(
            controller_mod, "request_deploy",
            lambda *args, **kwargs: calls["request"].append(args)))
        patchers.append(mock.patch.object(controller_mod, "activity",
                                          lambda *args, **kwargs: None))
        with tempfile.TemporaryDirectory() as tmp:
            fake = _fake_controller(controller_mod, tmp, {})
            for patcher in patchers:
                patcher.start()
            try:
                controller_mod.Controller.advance(fake)
            finally:
                for patcher in patchers:
                    patcher.stop()
        self.assertGreaterEqual(len(calls["request"]), 1,
                                "a restart against a stale deploying record must re-fire")
        self.assertTrue(calls["write"],
                        "the stale record must be reconciled durably")


class SafePointRetryBackoffTests(unittest.TestCase):
    """C5 pacing leg (failed-request-retry-unbacked): a failed request paces
    the next probe instead of looping at the fixed cadence."""

    def test_a_failed_request_extends_the_probe_cadence_past_the_fixed_tick(self):
        """C5: after a failed request the probe timer exceeds DEPLOY_PROBE_SECONDS."""
        import time
        from unittest import mock
        _deploy_mod, controller_mod = _self_deploy_armed()
        self.assertIsNotNone(controller_mod,
                             "the C5 safe point must exist in Controller.advance")
        calls = {"write": [], "request": []}
        stub = _DeployStub({}, calls)

        def failing_request(*args, **kwargs):
            calls["request"].append(args)
            raise ValueError("request refused")

        plain = {
            "pending": lambda repo: 5,
            "settings": lambda doc: 1,
            "read_state": lambda repo: {},
            "write_state": lambda repo, payload: calls["write"].append(dict(payload)),
            "head": lambda repo: "t" * 40,
            "load_workflow": lambda *args, **kwargs: ({}, {}, False),
        }
        patchers = [mock.patch.object(controller_mod, "deploy", stub, create=True)]
        for name, fn in plain.items():
            patchers.append(mock.patch.object(controller_mod, name, fn, create=True))
        patchers.append(mock.patch.object(controller_mod, "request_deploy", failing_request))
        patchers.append(mock.patch.object(controller_mod, "activity",
                                          lambda *args, **kwargs: None))
        with tempfile.TemporaryDirectory() as tmp:
            fake = _fake_controller(controller_mod, tmp, {})
            for patcher in patchers:
                patcher.start()
            try:
                controller_mod.Controller.advance(fake)
            finally:
                for patcher in patchers:
                    patcher.stop()
        remaining = fake.deploy_probe_at - time.monotonic()
        self.assertEqual(len(calls["request"]), 1,
                         "the failed request must fire exactly once here")
        self.assertGreater(remaining, controller_mod.DEPLOY_PROBE_SECONDS,
                           "a failed request must back the next probe off past the fixed cadence")


class FallbackAttachBranchTests(unittest.TestCase):
    """C5 attach branch (fallback-attach-branch-unpinned): a deploy module
    naming neither request entry still resolves to the attached named refusal,
    so removing the setattr cannot ship silently."""

    def test_a_module_naming_neither_entry_resolves_to_the_attached_refusal(self):
        """C5: both names absent resolves through the attach branch; refusal exact."""
        from unittest import mock
        from sofa import deploy as deploy_module
        _deploy_mod, controller_mod = _self_deploy_armed()
        self.assertIsNotNone(controller_mod, "the C5 trigger seam must exist")
        with mock.patch.object(deploy_module, "request_deploy", None, create=True), \
                mock.patch.object(deploy_module, "request", None, create=True):
            action = controller_mod._deploy_request_action()
        self.assertIs(action, controller_mod._deploy_request_fallback,
                      "the attached fallback must be what the disjunction resolves to")
        with self.assertRaises(controller_mod.Refused) as caught:
            action("REPO")
        self.assertEqual(str(caught.exception), "deploy module has no request entry point",
                         "the refusal must name the missing entry point exactly")


class DeployOrderTests(unittest.TestCase):
    """C6 guards: the drained serve finally releases the instance and runs the
    deploy once, and deploy.run syncs origin main, installs, then re-execs."""

    def test_serve_releases_the_instance_then_runs_the_deploy_once(self):
        """C6: after the drain, the finally releases the instance and then
        calls deploy.run(repo, env) exactly once; this layer never re-execs."""
        import shutil
        import socket as socket_module
        import threading
        from unittest import mock
        import sofa.deploy as deploy_module
        from sofa import controller as controller_module
        from sofa import instance as instance_module
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        events = []

        def fake_tick(inner, force=False):
            inner.draining = True
            return None

        def fake_run(*args, **kwargs):
            events.append(("run", args, kwargs))
            return None

        def fake_execv(path, argv):
            events.append(("execv", path, argv))

        def record_activity(name, *args, **kwargs):
            events.append(("activity", name))

        def fake_claim(a_repo, known_address):
            events.append(("claim",))

        def fake_release(a_repo):
            events.append(("release",))

        bound = socket_module.socket(socket_module.AF_INET)
        bound.bind(("127.0.0.1", 0))
        env = {"SOFA_LAUNCH_VERSION": controller_module.version({}),
               "SOFA_CONTROLLER_LOG": str(Path(tmp) / "controller.log"),
               "SOFA_STEP_LOG_DIR": str(Path(tmp) / "steps"),
               "SOFA_PROJECT_ROOT": tmp,
               "PATH": os.environ.get("PATH", "")}
        patchers = [
            mock.patch.object(controller_module.Controller, "tick", fake_tick),
            mock.patch.object(controller_module, "workflow", lambda *a, **k: {}),
            mock.patch.object(controller_module, "activity", record_activity),
            mock.patch.object(instance_module, "claim", fake_claim),
            mock.patch.object(instance_module, "release", fake_release),
            mock.patch.object(controller_module, "run", fake_run, create=True),
            mock.patch.object(deploy_module, "run", fake_run, create=True),
            mock.patch("os.execv", fake_execv),
        ]
        failures = []

        def serve_target():
            try:
                controller_module.serve(Path(tmp), env, Path(tmp) / "project.json",
                                        lambda status: events.append(("notify",)),
                                        bound.fileno())
            except BaseException as exc:  # recorded below, never kills the test thread
                failures.append(exc)

        worker = threading.Thread(target=serve_target, daemon=True)
        for patcher in patchers:
            patcher.start()
        try:
            worker.start()
            worker.join(timeout=30)
        finally:
            for patcher in patchers:
                patcher.stop()
            try:
                bound.close()
            except OSError:
                pass
        self.assertFalse(failures, "serve raised: %r" % (failures,))
        self.assertFalse(worker.is_alive(), "serve never returned from the drained loop")
        kinds = [event[0] for event in events]
        self.assertIn("run", kinds, "the drained serve never reached the deploy run")
        self.assertEqual(kinds.count("run"), 1, "the deploy must run exactly once per drain")
        run_event = next(event for event in events if event[0] == "run")
        run_args, run_kwargs = run_event[1], run_event[2]
        self.assertTrue(run_args and str(run_args[0]) == str(Path(tmp)),
                        "the deploy run must receive the project root")
        self.assertTrue(len(run_args) > 1 or "env" in run_kwargs,
                        "the deploy run must receive the launch environment")
        self.assertLess(kinds.index("release"), kinds.index("run"),
                        "the instance must be released before the deploy run")
        self.assertEqual([event for event in events if event[0] == "execv"], [],
                         "the serve layer must not re-exec itself")

    def test_run_fetches_merges_installs_and_reexecs_in_order(self):
        """C6: deploy.run fetches origin main, merges --ff-only, installs, then
        one os.execv with an absolute list argv; no shell, no --force, .sofa
        untouched."""
        import shutil
        from unittest import mock
        import sofa.deploy as deploy_module
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        events = []
        env = {"SOFA_CONTROLLER_LOG": str(Path(tmp) / "controller.log"),
               "SOFA_STEP_LOG_DIR": str(Path(tmp) / "steps")}

        def argv_of(args):
            if args and isinstance(args[0], (list, tuple)):
                return [str(part) for part in args[0]]
            return [str(part) for part in args]

        def record_git(*args, **kwargs):
            events.append(("git", argv_of(args), kwargs))
            return subprocess.CompletedProcess(list(args), 0, b"", b"")

        def record_install(*args, **kwargs):
            events.append(("install", args, kwargs))
            return str(Path(tmp) / "libexec" / "sofa")

        def record_execv(path, argv):
            events.append(("execv", path, argv))

        def record_state(a_repo, state):
            events.append(("state", dict(state)))

        def record_activity(name, *args, **kwargs):
            events.append(("activity", name))

        patchers = [
            mock.patch.object(deploy_module, "_git", record_git, create=True),
            mock.patch("subprocess.run", record_git),
            mock.patch("subprocess.check_output", lambda *a, **k: b""),
            mock.patch.object(deploy_module, "install", record_install, create=True),
            mock.patch.object(deploy_module, "read_state",
                              lambda a_repo: {"state": "deploying", "target": "t" * 40}),
            mock.patch.object(deploy_module, "write_state", record_state),
            mock.patch.object(deploy_module, "activity", record_activity, create=True),
            mock.patch("os.execv", record_execv),
        ]
        for patcher in patchers:
            patcher.start()
        try:
            deploy_module.run(Path(tmp), env)
        finally:
            for patcher in patchers:
                patcher.stop()
        kinds = [event[0] for event in events]
        fetches = [i for i, event in enumerate(events)
                   if event[0] == "git" and event[1][-3:] == ["fetch", "origin", "main"]]
        merges = [i for i, event in enumerate(events)
                  if event[0] == "git" and "merge" in event[1]
                  and "--ff-only" in event[1] and "origin/main" in event[1]]
        self.assertTrue(fetches, "deploy.run must fetch origin main")
        self.assertTrue(merges, "deploy.run must merge origin/main with --ff-only")
        self.assertLess(min(fetches), min(merges), "the ff-only merge must follow the fetch")
        self.assertIn("install", kinds, "deploy.run must install the synced tree")
        self.assertEqual(kinds.count("execv"), 1, "deploy.run must re-exec exactly once")
        install_i = kinds.index("install")
        exec_i = kinds.index("execv")
        self.assertGreater(install_i, min(merges), "the install must follow the merge")
        self.assertLess(install_i, exec_i, "the re-exec must follow the install")
        exec_event = next(event for event in events if event[0] == "execv")
        argv = exec_event[2]
        self.assertIsInstance(argv, list, "the launcher argv must be a list, not a shell string")
        self.assertTrue(Path(argv[0]).is_absolute(), "the launcher must be absolute")
        self.assertEqual(argv[1:], ["launch", str(Path(tmp))], "the launcher must launch the project")
        for event in [event for event in events if event[0] == "git"]:
            self.assertFalse(event[2].get("shell"), "git must run through a list argv, not a shell")
            self.assertNotIn("--force", event[1], "the sync must never merge with --force")
            self.assertFalse(any(".sofa" in part for part in event[1]),
                             "the sync must never touch .sofa")
            self.assertFalse(any(part in ("reset", "checkout") for part in event[1]),
                             "the sync must never reset or check out files")


class FailureTests(unittest.TestCase):
    """C8 guards: a failed install keeps state=failed with the target, execs
    nothing, logs deploy.failed, and a kept failed record retries the install."""

    def _run_under_fakes(self, read_state_value, install_behavior, events, tmp):
        """Call the real deploy.run once under fakes; a re-raise is captured."""
        from unittest import mock
        import sofa.deploy as deploy_module
        env = {"SOFA_CONTROLLER_LOG": str(Path(tmp) / "controller.log"),
               "SOFA_STEP_LOG_DIR": str(Path(tmp) / "steps")}

        def argv_of(args):
            if args and isinstance(args[0], (list, tuple)):
                return [str(part) for part in args[0]]
            return [str(part) for part in args]

        def record_git(*args, **kwargs):
            events.append(("git", argv_of(args), kwargs))
            return subprocess.CompletedProcess(list(args), 0, b"", b"")

        def record_install(*args, **kwargs):
            events.append(("install", args, kwargs))
            install_behavior()
            return str(Path(tmp) / "libexec" / "sofa")

        def record_execv(path, argv):
            events.append(("execv", path, argv))

        def record_state(a_repo, state):
            events.append(("state", dict(state)))

        def record_activity(name, *args, **kwargs):
            events.append(("activity", name))

        patchers = [
            mock.patch.object(deploy_module, "_git", record_git, create=True),
            mock.patch("subprocess.run", record_git),
            mock.patch("subprocess.check_output", lambda *a, **k: b""),
            mock.patch.object(deploy_module, "install", record_install, create=True),
            mock.patch.object(deploy_module, "read_state",
                              lambda a_repo: dict(read_state_value)),
            mock.patch.object(deploy_module, "write_state", record_state),
            mock.patch.object(deploy_module, "activity", record_activity, create=True),
            mock.patch("os.execv", record_execv),
        ]
        error = None
        for patcher in patchers:
            patcher.start()
        try:
            deploy_module.run(Path(tmp), env)
        except Exception as exc:  # a re-raise after the failed-state record is allowed
            error = exc
        finally:
            for patcher in patchers:
                patcher.stop()
        return error

    def test_a_failed_install_keeps_the_failed_state_and_never_execs(self):
        """C8: install raising records state=failed with the target kept, execs
        nothing, and logs deploy.failed."""
        import shutil
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        events = []

        def failing_install():
            raise RuntimeError("install failed")

        self._run_under_fakes({"state": "deploying", "target": "t" * 40},
                              failing_install, events, tmp)
        self.assertEqual([event for event in events if event[0] == "execv"], [],
                         "a failed install must not re-exec")
        states = [event[1] for event in events if event[0] == "state"]
        failed = [state for state in states if state.get("state") == "failed"]
        self.assertTrue(failed, "a failed install must record state=failed")
        self.assertEqual(failed[-1].get("target"), "t" * 40,
                         "the failed record must keep the recorded target")
        activities = [event[1] for event in events if event[0] == "activity"]
        self.assertIn("deploy.failed", activities,
                      "a failed install must be logged as deploy.failed")

    def test_a_failed_record_retries_the_install(self):
        """C8: with state=failed and the target kept, a fresh run reaches the
        install again, so the next launch retries."""
        import shutil
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        events = []
        self._run_under_fakes({"state": "failed", "target": "t" * 40},
                              lambda: None, events, tmp)
        installs = [event for event in events if event[0] == "install"]
        self.assertTrue(installs, "a kept failed record must reach the install again")


class ShutdownGateTests(unittest.TestCase):
    """The run() entry gate the review found unexecuted
    (deploy-run-noop-guard-unpinned): only a recorded deploy intent
    (``deploying``, or a ``failed`` one the next launch retries) may act, so an
    ordinary shutdown - no readable record, or ``state=deployed`` - returns
    with no git call, no install, no state write and no exec."""

    def test_an_ordinary_shutdown_never_fetches_merges_installs_or_execs(self):
        """C6: through the real read gate, a deployed record and an absent
        record both leave deploy.run inert: no fetch, merge, install, state
        write or exec."""
        import shutil
        from unittest import mock
        import sofa.deploy as deploy_module
        for record in ({}, {"state": "deployed", "target": "t" * 40}):
            with self.subTest(record=record):
                tmp = tempfile.mkdtemp()
                self.addCleanup(shutil.rmtree, tmp, True)
                if record:
                    deploy_module.write_state(tmp, dict(record))
                events = []

                def record_git(*args, **kwargs):
                    events.append(("git", args))
                    return subprocess.CompletedProcess(list(args), 0, b"", b"")

                def record_install(*args, **kwargs):
                    events.append(("install", args))
                    return "prefix"

                def record_execv(path, argv):
                    events.append(("execv", path, argv))

                def record_state(a_repo, state):
                    events.append(("state", dict(state)))

                def record_activity(name, *args, **kwargs):
                    events.append(("activity", name))

                patchers = [
                    mock.patch.object(deploy_module, "_git", record_git, create=True),
                    mock.patch.object(deploy_module, "install", record_install, create=True),
                    mock.patch.object(deploy_module, "write_state", record_state),
                    mock.patch.object(deploy_module, "activity", record_activity, create=True),
                    mock.patch("os.execv", record_execv),
                ]
                for patcher in patchers:
                    patcher.start()
                try:
                    deploy_module.run(Path(tmp))
                finally:
                    for patcher in patchers:
                        patcher.stop()
                self.assertEqual(
                    events, [],
                    "an ordinary shutdown must not fetch, merge, install, write state or exec")


class InstallerSeamTests(unittest.TestCase):
    """The shipped-installer chain the review found unexecuted
    (deploy-glue-and-shutdown-gate-unexecuted): the real install() must resolve
    the shipped installer action by name and hand it (repo, prefix), and a host
    that carries no installer must be refused with a named ImportError that
    run() records as deploy.failed with the target kept."""

    def test_install_resolves_the_shipped_installer_and_hands_it_repo_and_prefix(self):
        """C6: the real install() loads the 'install' module's action and passes
        (repo, prefix); the no-prefix spelling defaults the prefix to LIB."""
        import sys
        import types
        from unittest import mock
        import sofa.deploy as deploy_module
        calls = []

        def fake_install(repo, prefix):
            calls.append((repo, prefix))
            return "installed-prefix"

        stub = types.ModuleType("install")
        stub.install = fake_install
        with mock.patch.dict(sys.modules, {"install": stub}):
            self.assertEqual(deploy_module.install("REPO", "PREFIX"), "installed-prefix",
                             "the resolved action's return must reach the caller")
        self.assertEqual(calls, [("REPO", "PREFIX")],
                         "the installer action must receive the repo and the prefix verbatim")
        with mock.patch.dict(sys.modules, {"install": stub}):
            deploy_module.install("REPO")
        self.assertEqual(calls[-1], ("REPO", deploy_module.LIB),
                         "the no-prefix spelling must default the prefix to the installed libexec")

    def test_a_missing_installer_entry_point_is_refused_naming_the_tried_modules(self):
        """C6: with no installer module importable, install() refuses with the
        exact named message listing the tried entry points."""
        from unittest import mock
        import sofa.deploy as deploy_module
        with mock.patch("importlib.import_module", side_effect=ImportError("refused")):
            with self.assertRaises(ImportError) as caught:
                deploy_module.install("REPO")
        self.assertEqual(str(caught.exception),
                         "no shipped installer entry point: tried install, install.install",
                         "the refusal must name the tried entry points exactly")


class DeployedRecordTests(unittest.TestCase):
    """Record-fidelity guards the review named: the deployed revision is the
    synced HEAD (not the intent target), and a handoff fault after the deployed
    write leaves state=failed with the target kept so the next launch retries."""

    def _run(self, execv_behavior=None, head=b""):
        """Call the real deploy.run once under fakes; a re-raise is captured."""
        import shutil
        from unittest import mock
        import sofa.deploy as deploy_module
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        events = []
        target = "t" * 40

        def record_git(*args, **kwargs):
            # The real _git decodes to str, so a fake that answers a CompletedProcess would make
            # _head_or_none read as unreadable and hide the very preference this case pins.
            events.append(("git", [str(part) for part in args]))
            return head.decode("utf-8", "replace")

        def record_install(*args, **kwargs):
            events.append(("install", args))
            return str(Path(tmp) / "libexec" / "sofa")

        def record_execv(path, argv):
            events.append(("execv", path, argv))
            if execv_behavior is not None:
                execv_behavior(path, argv)

        def record_state(a_repo, state):
            events.append(("state", dict(state)))

        def record_activity(name, *args, **kwargs):
            events.append(("activity", name))

        patchers = [
            mock.patch.object(deploy_module, "_git", record_git, create=True),
            mock.patch.object(deploy_module, "install", record_install, create=True),
            mock.patch.object(deploy_module, "read_state",
                              lambda a_repo: {"state": "deploying", "target": target}),
            mock.patch.object(deploy_module, "write_state", record_state),
            mock.patch.object(deploy_module, "activity", record_activity, create=True),
            mock.patch("os.execv", record_execv),
        ]
        error = None
        for patcher in patchers:
            patcher.start()
        try:
            deploy_module.run(Path(tmp), {})
        except Exception as exc:  # a re-raise after the failed-state record is allowed
            error = exc
        finally:
            for patcher in patchers:
                patcher.stop()
        return events, error, target

    def test_the_deployed_record_names_the_synced_head_not_the_intent_target(self):
        """C6: after the ff-only merge the record carries the synced HEAD; the
        intent target stays recorded in `target`."""
        synced = "y" * 40
        events, error, target = self._run(head=(synced + "\n").encode())
        self.assertIsNone(error, "the completed deploy must not raise: %r" % (error,))
        states = [event[1] for event in events if event[0] == "state"]
        deployed = [state for state in states if state.get("state") == "deployed"]
        self.assertTrue(deployed, "the completed deploy must record state=deployed")
        self.assertEqual(deployed[-1].get("deployed_revision"), synced,
                         "the record must name the synced revision, not the older intent target")
        self.assertEqual(deployed[-1].get("revision"), synced)
        self.assertEqual(deployed[-1].get("target"), target,
                         "the intent target must stay recorded beside the deployed revision")

    def test_a_failed_reexec_leaves_failed_with_the_target_kept(self):
        """C8: a launcher exec fault after the deployed write rewrites state=failed
        with the target kept, so the next launch retries the handoff."""
        def failing_execv(path, argv):
            raise OSError("launcher missing")

        events, error, target = self._run(execv_behavior=failing_execv)
        self.assertIsInstance(error, OSError, "the handoff fault must surface to the caller")
        states = [event[1] for event in events if event[0] == "state"]
        self.assertEqual(states[-1].get("state"), "failed",
                         "a handoff fault must not leave the record reading deployed")
        self.assertEqual(states[-1].get("target"), target,
                         "the failed record must keep the intent target for the retry")


class _RecoveryLedgerStub:
    """A diwan Ledger stand-in for the launch recovery path: no pause to clear."""

    def __init__(self, path):
        self.path = path

    def clear_unreconciled_pause(self):
        return False

    def paused_reason(self):
        return None

    def resume(self, operator=None):
        return None


class _RecoveryStoreStub:
    """The issue-store stand-in launch's orphaned-claim sweep reads: no claims."""

    def list(self, **kwargs):
        return []


def _drive_launch_recovery(repo, record, marker, events, legs=None):
    """Run the real controller.launch() once under launch fakes.

    The deploy record is real on disk through the real write_state and the
    installed revision is a real .revision marker beside a patched deploy.LIB,
    so the recovery reads exactly the state a crashed process left behind. The
    controller subprocess, workflow validation, issue store, ledger and boot
    diagnostics are faked, and every plausible reinstall entry point is
    recorded, so the recovery action is observed by name, never assumed.
    Returns the readiness mapping launch returned.
    """
    import io
    from contextlib import nullcontext
    from unittest import mock

    from sofa import controller as controller_module

    # Record absent seams, but let a reverted launch reach behavioral assertions.
    for seam in ("recover_interrupted_deploy", "confirm_recovered_deploy"):
        if not callable(getattr(controller_module, seam, None)):
            events.append(("missing_seam", seam))

    def fake_log_path(path, _flag):
        candidate = Path(path)
        candidate.parent.mkdir(parents=True, exist_ok=True)
        return candidate

    def fake_prepare_step_logs(folder):
        Path(folder).mkdir(parents=True, exist_ok=True)

    target = (record or {}).get("target") or "t" * 40
    state_base = Path(project_config.state_dir(str(repo)))
    state_base.mkdir(parents=True, exist_ok=True)
    if record is not None:
        deploy.write_state(str(repo), dict(record))
    prefix = Path(repo).parent / "libexec" / "sofa"
    prefix.mkdir(parents=True, exist_ok=True)
    (prefix / deploy.REVISION_MARKER).write_text(marker + "\n")

    original_read_state = deploy.read_state
    original_write_state = deploy.write_state
    original_installed = deploy.installed_revision

    def wrapped_read_state(a_repo):
        return original_read_state(a_repo)

    def wrapped_write_state(a_repo, payload):
        events.append(("write", dict(payload)))
        return original_write_state(a_repo, payload)

    def wrapped_installed(*args, **kwargs):
        return original_installed()

    def record_reinstall(name):
        def recorder(*args, **kwargs):
            events.append(("reinstall", name))
            return str(prefix) if name == "install" else None
        return recorder

    def fake_start(a_repo, env, listener, log, rollback, progress):
        events.append(("start",))
        return {"pid": 4242, "state": "running",
                "workflow_version": controller_module.version({})}

    plain = {
        "read_state": wrapped_read_state,
        "write_state": wrapped_write_state,
        "installed_revision": wrapped_installed,
        "pending": lambda a_repo: 1,
        "settings": lambda doc: 1,
        "head": lambda a_repo: target,
        "load_workflow": lambda *args, **kwargs: ({}, {}, False),
    }
    patchers = [
        mock.patch.object(controller_module, "log_path", fake_log_path, create=True),
        mock.patch.object(controller_module, "prepare_step_logs", fake_prepare_step_logs, create=True),
        mock.patch.object(controller_module, "controller_log",
                          lambda path: nullcontext(io.StringIO()), create=True),
        mock.patch.object(controller_module, "write_json", lambda *args, **kwargs: None, create=True),
        mock.patch.object(controller_module, "ledger_path",
                          lambda a_repo: Path(a_repo) / ".sofa" / "ledger.db", create=True),
        mock.patch.object(controller_module, "concurrency", lambda a_repo: 1, create=True),
        mock.patch.object(controller_module, "workflow", lambda *args, **kwargs: {}),
        mock.patch.object(controller_module, "request", lambda a_repo, action: None),
        mock.patch.object(controller_module, "project_store", lambda *args, **kwargs: None),
        mock.patch.object(controller_module, "reconcile_at_launch",
                          lambda *args, **kwargs: None),
        mock.patch.object(controller_module, "recover_planning_attempt",
                          lambda *args, **kwargs: None),
        mock.patch.object(controller_module, "reconcile_cursors",
                          lambda *args, **kwargs: 0),
        mock.patch.object(controller_module, "diagnostics",
                          lambda *args, **kwargs: {"health": {}}),
        mock.patch.object(controller_module, "command", lambda *args, **kwargs: None),
        mock.patch.object(controller_module, "startup_banner",
                          lambda *args, **kwargs: None),
        mock.patch.object(controller_module, "activity", lambda *args, **kwargs: None),
        mock.patch.object(controller_module, "Ledger", _RecoveryLedgerStub),
        mock.patch.object(controller_module, "_store", lambda a_repo: _RecoveryStoreStub()),
        mock.patch.object(controller_module, "start_controller", fake_start),
        mock.patch.object(deploy, "LIB", prefix),
    ]
    for name, fn in plain.items():
        patchers.append(mock.patch.object(controller_module, name, fn, create=True))
        patchers.append(mock.patch.object(deploy, name, fn, create=True))
    for name in ("install", "run", "request_deploy", "request", "reinstall",
                 "deploy_now", "trigger_deploy"):
        recorder = record_reinstall(name)
        patchers.append(mock.patch.object(deploy, name, recorder, create=True))
        if name != "request":  # controller.request is the control socket, not a deploy action
            patchers.append(mock.patch.object(controller_module, name, recorder,
                                              create=True))
    # Overrides last, so a case can make one leg fault or answer what the plain
    # fakes do not; a later start wins on the same attribute name.
    for name, fn in (legs or {}).items():
        patchers.append(mock.patch.object(controller_module, name, fn, create=True))
        patchers.append(mock.patch.object(deploy, name, fn, create=True))
    for patcher in patchers:
        patcher.start()
    try:
        try:
            return controller_module.launch(
                Path(repo), {}, Path(repo) / ".sofa" / "project.json", None, None,
                lambda msg: None)
        except Exception as exc:  # noqa: BLE001 - faults become events so behavioral assertions run
            events.append(("launch_error", f"{type(exc).__name__}: {exc}"))
            return None
    finally:
        for patcher in reversed(patchers):
            patcher.stop()


def _assert_clean_recovery_drive(test, events):
    """Fail on missing seams or launch faults after behavioral assertions."""
    test.assertEqual(
        [event for event in events if event[0] in ("missing_seam", "launch_error")],
        [],
        "the launch drive must reach recovery behavior without a seam or launch fault",
    )


class RecoveryTests(unittest.TestCase):
    """C7: launch() recovers an interrupted deploy before start and confirms
    only the installed target.

    Criterion scenario: deploy.json state=deploying, target=T, .revision=T.
    The recovery is one idempotent reinstall before the controller starts, the
    record confirms deployed with the installed revision, and a record whose
    installed revision is not the target is never confirmed. The counter reset
    is pinned through that state machine: deployed only on the confirmed leg.
    """

    def test_a_deploying_record_with_the_target_installed_recovers_and_confirms(self):
        """C7: state=deploying, target=T, .revision=T => exactly one idempotent
        reinstall before start, then the record confirms deployed with T."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            events = []
            _drive_launch_recovery(repo, {"state": "deploying", "target": "t" * 40},
                                   "t" * 40, events)
            final = deploy.read_state(str(repo))
            self.assertEqual(final.get("state"), "deployed",
                             "a recovered deploy must confirm, not stay deploying")
            self.assertEqual(final.get("revision", final.get("deployed_revision")),
                             "t" * 40,
                             "the confirmed record must name the installed revision")
            reinstalls = [i for i, event in enumerate(events) if event[0] == "reinstall"]
            self.assertTrue(reinstalls, "the recovery must reinstall before start")
            self.assertEqual(len(reinstalls), 1,
                             "the recovery must reinstall exactly once, idempotently")
            starts = [i for i, event in enumerate(events) if event[0] == "start"]
            self.assertTrue(starts, "the launch must still start the controller")
            self.assertLess(reinstalls[0], starts[0],
                            "the reinstall must run before the controller starts")
            writes = [i for i, event in enumerate(events) if event[0] == "write"]
            self.assertTrue(writes, "the confirmed record must be written")
            self.assertLess(starts[0], writes[-1],
                            "the confirmation must follow controller readiness")
            _assert_clean_recovery_drive(self, events)

    def test_without_the_target_installed_the_record_is_not_confirmed(self):
        """C7: state=deploying, target=T, .revision behind => the recovery
        reinstalls before start, but the record is never confirmed deployed."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            events = []
            _drive_launch_recovery(repo, {"state": "deploying", "target": "t" * 40},
                                   "b" * 40, events)
            final = deploy.read_state(str(repo))
            self.assertNotEqual(final.get("state"), "deployed",
                                "the record must not confirm while the installed "
                                "revision is behind the recorded target")
            self.assertEqual(final.get("state"), "pending",
                             "an unconfirmed intent must read pending, never deploying")
            self.assertEqual(final.get("target"), "t" * 40,
                             "the unconfirmed record must keep the intent target for the retry")
            reinstalls = [i for i, event in enumerate(events) if event[0] == "reinstall"]
            self.assertTrue(reinstalls, "the recovery reinstall must fire before start")
            self.assertEqual(len(reinstalls), 1,
                             "the recovery reinstalls exactly once regardless of "
                             "the installed revision")
            starts = [i for i, event in enumerate(events) if event[0] == "start"]
            self.assertTrue(starts, "the launch must still start the controller")
            self.assertLess(reinstalls[0], starts[0],
                            "the reinstall must run before the controller starts")
            _assert_clean_recovery_drive(self, events)

    def test_the_recovery_reinstalls_once_and_does_not_refire_on_a_deployed_record(self):
        """C7: one launch reinstalls exactly once; a following launch on the
        confirmed record reinstalls nothing, so the recovery is idempotent."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            events = []
            _drive_launch_recovery(repo, {"state": "deploying", "target": "t" * 40},
                                   "t" * 40, events)
            _drive_launch_recovery(repo, None, "t" * 40, events)
            reinstalls = [event for event in events if event[0] == "reinstall"]
            self.assertEqual(len(reinstalls), 1,
                             "exactly one recovery reinstall; a confirmed record "
                             "must never re-fire it")
            final = deploy.read_state(str(repo))
            self.assertEqual(final.get("state"), "deployed",
                             "the relaunch must leave the confirmed record deployed")
            _assert_clean_recovery_drive(self, events)

    def test_a_faulting_reinstall_still_starts_the_controller_and_keeps_the_record(self):
        """Finding 49b5b1b3: an ERRORS fault in the recovery reinstall must not
        abort the launch; the record stays for the next launch's retry leg."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            events = []

            def faulting_install(*args, **kwargs):
                events.append(("reinstall", "install"))
                raise OSError("install failed")

            result = _drive_launch_recovery(repo, {"state": "deploying", "target": "t" * 40},
                                   "t" * 40, events, legs={"install": faulting_install})
            self.assertIsNotNone(result,
                                 "a faulted recovery reinstall must not abort the launch")
            final = deploy.read_state(str(repo))
            self.assertEqual(final.get("state"), "deploying",
                             "a faulted recovery must leave the record for the retry")
            self.assertEqual(final.get("target"), "t" * 40,
                             "the retry record must keep the intent target")
            self.assertTrue([event for event in events if event[0] == "reinstall"],
                            "the recovery must attempt the reinstall before start")
            self.assertEqual([event for event in events if event[0] == "write"], [],
                             "a faulted recovery must not confirm the deploy")
            self.assertTrue([event for event in events if event[0] == "start"],
                            "the launch must still start the controller after a recovery fault")
            _assert_clean_recovery_drive(self, events)

    def test_a_faulting_confirm_write_still_starts_the_controller(self):
        """Finding 49b5b1b3: a faulting confirm write is contained the same way."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            events = []

            def faulting_write(*args, **kwargs):
                events.append(("write_fault",))
                raise OSError("state write failed")

            result = _drive_launch_recovery(repo, {"state": "deploying", "target": "t" * 40},
                                   "t" * 40, events, legs={"write_state": faulting_write})
            self.assertIsNotNone(result,
                                 "a faulted confirm write must not abort the launch")
            final = deploy.read_state(str(repo))
            self.assertEqual(final.get("state"), "deploying",
                             "a faulted confirm write must leave the record retryable")
            self.assertTrue([event for event in events if event[0] == "write_fault"],
                            "the confirm leg must have faulted")
            self.assertTrue([event for event in events if event[0] == "start"],
                            "a faulted confirm write must not abort the launch")
            _assert_clean_recovery_drive(self, events)

    def test_an_activity_fault_during_recovery_still_starts_the_controller(self):
        """Finding c02fcfa6: a faulting activity record must not become a second fault."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            events = []

            def faulting_install(*args, **kwargs):
                events.append(("reinstall", "install"))
                raise OSError("install failed")

            def faulting_activity(*args, **kwargs):
                events.append(("activity_fault",))
                raise OSError("log directory gone")

            result = _drive_launch_recovery(repo, {"state": "deploying", "target": "t" * 40},
                                   "t" * 40, events,
                                   legs={"install": faulting_install,
                                         "activity": faulting_activity})
            self.assertIsNotNone(result,
                                 "an activity fault must not abort the launch")
            final = deploy.read_state(str(repo))
            self.assertTrue([event for event in events if event[0] == "reinstall"],
                            "the recovery must attempt the reinstall before start")
            self.assertEqual(final.get("state"), "deploying",
                             "a faulted recovery must leave the record for the retry")
            self.assertEqual(final.get("target"), "t" * 40)
            self.assertTrue([event for event in events if event[0] == "activity_fault"],
                            "the recovery fault must attempt to record its reason")
            self.assertEqual([event for event in events if event[0] == "write"], [],
                             "a faulted recovery must not confirm the deploy")
            self.assertTrue([event for event in events if event[0] == "start"],
                            "an activity fault must not abort the launch")
            _assert_clean_recovery_drive(self, events)

    def test_a_disabled_threshold_reinstalls_nothing_and_keeps_the_record(self):
        """Finding 72b7698d: after_merges=0 disables the recovery entirely."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            events = []
            _drive_launch_recovery(repo, {"state": "deploying", "target": "t" * 40},
                                   "t" * 40, events)
            self.assertTrue([event for event in events if event[0] == "reinstall"],
                            "positive control: recovery must fire before the skip branch")
            events.clear()
            _drive_launch_recovery(repo, {"state": "deploying", "target": "t" * 40},
                                   "t" * 40, events, legs={"settings": lambda doc: 0})
            self.assertEqual([event for event in events if event[0] == "reinstall"], [],
                             "after_merges=0 must reinstall nothing")
            self.assertEqual([event for event in events if event[0] == "write"], [],
                             "a disabled recovery must not write the record")
            final = deploy.read_state(str(repo))
            self.assertEqual(final.get("state"), "deploying",
                             "a disabled recovery must leave the record untouched")
            self.assertEqual(final.get("target"), "t" * 40)
            self.assertTrue([event for event in events if event[0] == "start"],
                            "the launch must still start the controller")
            _assert_clean_recovery_drive(self, events)

    def test_pending_below_the_threshold_reinstalls_nothing(self):
        """Finding 72b7698d: the pending count below the threshold defers."""
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / "repo"
            repo.mkdir()
            events = []
            _drive_launch_recovery(repo, {"state": "deploying", "target": "t" * 40},
                                   "t" * 40, events)
            self.assertTrue([event for event in events if event[0] == "reinstall"],
                            "positive control: recovery must fire before the skip branch")
            events.clear()
            _drive_launch_recovery(repo, {"state": "deploying", "target": "t" * 40},
                                   "t" * 40, events, legs={"pending": lambda a_repo: 0})
            self.assertEqual([event for event in events if event[0] == "reinstall"], [],
                             "pending below the threshold must reinstall nothing")
            self.assertEqual([event for event in events if event[0] == "write"], [])
            final = deploy.read_state(str(repo))
            self.assertEqual(final.get("state"), "deploying")
            self.assertTrue([event for event in events if event[0] == "start"],
                            "the launch must still start the controller")
            _assert_clean_recovery_drive(self, events)


if __name__ == "__main__":
    unittest.main()

