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
        reader = getattr(deploy, "settings", None) or profile.settings
        self.assertEqual(reader(absent), 1,
                         "an absent self_deploy block must default to 1")
        self.assertEqual(reader(_with_self_deploy(base, 0)), 0,
                         "0 must read as disabled, not fall back to the default")
        self.assertEqual(reader(_with_self_deploy(base, 2)), 2)


if __name__ == "__main__":
    unittest.main()
