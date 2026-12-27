import ast
import concurrent.futures
import inspect
import json
import sqlite3
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from diwan import Ledger, PROJECT_ACTOR, Refused, identity, units
from sofa.runner import (FIELDS, classification_referee_note, internal_style, operator_answer_note, result,
                         validate_step, worktree)


def git(repo, *args):
    """Run one git command in ``repo`` and return its stripped stdout.

    ``check=True`` is deliberate: a failing bootstrap step raises CalledProcessError
    instead of returning empty text, so a half-built fixture cannot look committed.
    """
    return subprocess.run(["git", *args], cwd=repo, check=True,
                          capture_output=True, text=True).stdout.strip()


def repo(root, files=None, allow_empty=False, object_format=None):
    """Bootstrap a committed ``root/repo`` fixture and return it with its HEAD revision.

    A dict value that is a ``Path`` is written as a symlink to that target, because the
    worktree guard refuses a checked-out symlink and the fixture must be able to commit
    one; any other string value is written as a regular file.
    """
    path = Path(root) / "repo"
    path.mkdir()
    git(path, "init", *(["--object-format=" + object_format] if object_format else []))
    git(path, "config", "user.email", "fixture@example.invalid")
    git(path, "config", "user.name", "Fixture")
    git(path, "config", "commit.gpgsign", "false")
    for name, body in (files or {}).items():
        target = path / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(body, Path):
            target.symlink_to(body)
        else:
            target.write_text(body)
    if allow_empty:
        git(path, "commit", "--allow-empty", "-m", "fixture")
    else:
        git(path, "add", "-A")
        git(path, "commit", "-m", "fixture")
    return path, git(path, "rev-parse", "HEAD")


class ResearchCarryWriteGuard(unittest.TestCase):
    """protect-tests guard for the research-carry lost-update sensor (criterion c1).

    Contract under test: persisting the run-scoped research-carry digest must
    not rewrite unrelated metadata. The fake store appends a concurrent step run
    after ``issue()`` and before ``update()``; a stale whole-metadata write
    replaces the array and drops it, while a revision compare-and-swap is
    refused and retried from a fresh read. Red at base by design: the case
    states the contract the concurrency fix must implement, never today's output.
    """

    DIGEST = "sha256:guard-concurrent"

    def test_a_concurrent_metadata_key_survives_the_research_carry_write(self):
        from sofa.runner import _remember_research

        stored = {"sofa": {"schema_version": 1, "step_runs": ["existing-run"]}}

        class ConcurrentStore:
            """Store whose record gains a concurrent step run before the write.

            Whole-metadata updates merge nested objects and replace arrays, the
            real store semantics, so the caller's stale ``sofa.step_runs``
            snapshot drops what another writer appended. A revision
            compare-and-swap refuses that write and the fresh read keeps it.
            """

            def __init__(self):
                self.reads = []
                self.updates = []
                self.concurrent = False
                self.rev = 1

            def issue(self, iid):
                self.reads.append(iid)
                return {"id": iid, "rev": self.rev,
                        "metadata": json.loads(json.dumps(stored))}

            def update(self, iid, **kwargs):
                self.updates.append({"item": iid, **kwargs})
                if not self.concurrent:
                    # Another writer appends a step run after the caller's snapshot.
                    stored["sofa"]["step_runs"].append("controller-run-1")
                    self.concurrent = True
                    self.rev += 1
                expected = kwargs.get("expected_revision", kwargs.get("guard"))
                if expected is not None and expected != self.rev:
                    raise ValueError("stale write: the record moved since the read")
                if isinstance(kwargs.get("metadata"), dict):
                    # Real store semantics: nested objects merge, arrays replace.
                    self._merge(kwargs["metadata"])
                else:
                    self._merge({key: value for key, value in kwargs.items()
                                 if isinstance(value, dict)})
                self.rev += 1
                return {"id": iid, "rev": self.rev,
                        "metadata": json.loads(json.dumps(stored))}

            def update_sofa_field(self, iid, key, value):
                self.updates.append({"item": iid, "field": key, "value": value})
                stored.setdefault("sofa", {})[key] = value
                self.rev += 1
                return {"id": iid, "rev": self.rev,
                        "metadata": json.loads(json.dumps(stored))}

            def merge_metadata(self, iid, patch, expected_revision=None):
                self.updates.append({"item": iid, "patch": patch})
                if expected_revision is not None and expected_revision != self.rev:
                    raise ValueError("stale write: the record moved since the read")
                self._merge(patch if isinstance(patch, dict) else {})
                self.rev += 1
                return {"id": iid, "rev": self.rev,
                        "metadata": json.loads(json.dumps(stored))}

            def __getattr__(self, name):
                # Any other store API the fix introduces is modeled as a merge,
                # so the guard binds the concurrent-key contract, not one API.
                def merge_call(*args, **kwargs):
                    self.updates.append({"api": name})
                    self._merge({key: value for key, value in kwargs.items()
                                 if isinstance(value, dict)})
                    self.rev += 1
                    return {"id": args[0] if args else None, "rev": self.rev,
                            "metadata": json.loads(json.dumps(stored))}
                return merge_call

            def _merge(self, patch):
                # Real store semantics: nested objects merge, arrays replace.
                for key, value in patch.items():
                    if isinstance(value, dict) and isinstance(stored.get(key), dict):
                        self._merge_into(stored[key], value)
                    else:
                        stored[key] = json.loads(json.dumps(value))

            def _merge_into(self, target, patch):
                for key, value in patch.items():
                    if isinstance(value, dict) and isinstance(target.get(key), dict):
                        self._merge_into(target[key], value)
                    else:
                        target[key] = json.loads(json.dumps(value))

        store = ConcurrentStore()
        with patch("sofa.research.research_carry", return_value=self.DIGEST):
            _remember_research(store, "sofa-guard", "attempt-log")
        self.assertEqual(stored["sofa"].get("step_runs"),
                         ["existing-run", "controller-run-1"],
                         "the research-carry write dropped a concurrent step run")
        self.assertEqual(stored["sofa"].get("research_carry"), self.DIGEST,
                         "the research-carry digest must still be persisted")
        # grep half of c1: a whole-metadata store.update(..., metadata=...) write
        # must carry the revision compare-and-swap, or be a field-scoped update.
        calls = ast.parse(inspect.getsource(_remember_research))
        whole = [node for node in ast.walk(calls) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Attribute) and node.func.attr == "update"
                 and any(keyword.arg == "metadata" for keyword in node.keywords)]
        guarded = [node for node in whole
                   if any(keyword.arg in ("expected_revision", "guard")
                          for keyword in node.keywords)]
        self.assertTrue(not whole or len(guarded) == len(whole),
                        "a whole-metadata update must carry a revision compare-and-swap")


class OperatorAnswerNoteTests(unittest.TestCase):
    def test_a_classification_with_an_answer_is_told_it_is_settled(self):
        for step in ("separate-defects", "classify", "classify-indirect"):
            with self.subTest(step=step):
                note = operator_answer_note(step, "Owned by sofa-6y76; do not widen.")
                self.assertIn("Owned by sofa-6y76; do not widen.", note)
                self.assertIn("the answer is binding", note)
                self.assertIn("never repeat a question already answered", note)

    def test_other_steps_and_missing_answers_get_no_note(self):
        self.assertEqual(operator_answer_note("classify", None), "")
        self.assertEqual(operator_answer_note("classify", ""), "")
        self.assertEqual(operator_answer_note("implement", "some answer"), "")

    def test_a_deferred_classification_question_gets_a_referee_brief(self):
        note = classification_referee_note(
            {"classification_referee_question": "TypedDict or dataclasses?"})
        self.assertIn("TypedDict or dataclasses?", note)
        self.assertIn("independent referee", note)
        self.assertIn("No operator answer exists", note)
        dedupe = classification_referee_note(
            {"classification_referee_question": "Same work or not?", "classification_referee_resume": "dedupe"})
        self.assertIn("dedupe pass deferred", dedupe)
        self.assertIn("unique or duplicates", dedupe)
        self.assertEqual(classification_referee_note({}), "")
        self.assertEqual(classification_referee_note({"classification_referee_question": None}), "")


class InternalStyleTests(unittest.TestCase):
    def test_machine_steps_are_terse_and_review_text_is_not(self):
        for step in ("implement", "protect-tests", "classify", "dedupe", "reproduce", "verify-done",
                     "diagnostic-coverage"):
            with self.subTest(step=step):
                self.assertIn("caveman style", internal_style(step))
        for step in ("adversarial-review", "review-prepare"):
            with self.subTest(step=step):
                self.assertEqual(internal_style(step), "")


class WorktreeTests(unittest.TestCase):
    def test_empty_source_and_profile_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()  # git reports real paths, not a symlinked temp root
            checkout, revision = repo(root, {"README.md": "fixture\n", "TODO.md": "- fixture\n"})
            self.assertRegex(revision, r"^[0-9a-f]{40}$")
            name = "a" * 32

            # C2: source_file is None here, so the empty category worktree holds no source file.
            state = root / "state"
            state.mkdir()
            tree = Path(worktree(state, checkout, revision, name))
            self.assertEqual(tree, state / name)
            self.assertEqual({p.name for p in tree.iterdir()}, {".git"})

            again = Path(worktree(state, checkout, revision, name))
            self.assertEqual(again, tree)
            self.assertEqual({p.name for p in again.iterdir()}, {".git"})

            other = root / "other-state"
            other.mkdir()
            sparse = Path(worktree(other, checkout, revision, "b" * 32, source_file="TODO.md"))
            self.assertEqual(sparse, other / ("b" * 32))
            self.assertEqual({p.name for p in sparse.iterdir()}, {".git", "TODO.md"})

    def test_sha256_checkout_uses_a_sha256_source_store_and_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            checkout, revision = repo(root, {"README.md": "fixture\n", "TODO.md": "- fixture\n"},
                                      object_format="sha256")
            self.assertRegex(revision, r"^[0-9a-f]{64}$")
            state = root / "state"
            state.mkdir()
            name = "8" * 32
            tree = Path(worktree(state, checkout, revision, name, source_file="TODO.md"))
            self.assertEqual(tree, state / name)
            self.assertEqual({p.name for p in tree.iterdir()}, {".git", "TODO.md"})
            self.assertTrue((state / "source-sha256.git").is_dir())
            self.assertFalse((state / "source.git").exists())
            self.assertEqual(Path(worktree(state, checkout, revision, name, source_file="TODO.md")), tree)
            from sofa.research import snapshot
            with snapshot(tree, revision) as source:
                history = Path(source).parent / "git"
                head = subprocess.run(["git", "--git-dir", str(history), "rev-parse", "HEAD"],
                                      capture_output=True, text=True, check=True).stdout.strip()
                self.assertEqual(head, revision)
                self.assertEqual((Path(source) / "TODO.md").read_text(), "- fixture\n")

    def test_symlinked_source_file_is_refused(self):
        # A source file checked out as a symlink escapes the read-only worktree, so
        # worktree() must refuse it even though the sparse content matches expected.
        # TODO.md is the only sparse path in this fixture, so the refusal has to
        # come from the symlink check that follows the sparse-content check.
        # The fixture assumes a POSIX-like platform where git checks a mode-120000
        # entry out as a real symlink; elsewhere the refusal is unreachable, so the
        # test errors loudly instead of passing silently.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()  # git reports real paths, not a symlinked temp root
            checkout, revision = repo(root, {"README.md": "fixture\n", "TODO.md": Path("README.md")})
            state = root / "state"
            state.mkdir()
            with self.assertRaisesRegex(Refused, "unsafe or changed category-only worktree"):
                worktree(state, checkout, revision, "c" * 32, source_file="TODO.md")

    def test_a_poisoned_worktree_heals_instead_of_blocking_every_retry(self):
        # c1 sensor for the poisoned-worktree finding (runner-worktree-poisoned-tree).
        # Contract under protection: a worktree that fails verification must not be
        # left in place -- worktree() either repairs it in place and returns a tree
        # matching the pin, or removes it so the next attempt recreates it from the
        # pinned revision. Wrong change guarded (the base behaviour): a failed
        # verification leaves the tree on disk, so the next call sees tree.exists()
        # true, skips recreation, re-runs the same verification against the same bad
        # tree and raises Refused again -- every retry is blocked until manual
        # cleanup. Red at base; green once a failed verification removes or repairs
        # the tree.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()  # git reports real paths, not a symlinked temp root
            checkout, revision = repo(root, {"README.md": "fixture\n"})
            state = root / "state"
            state.mkdir()
            name = "1" * 32
            tree = Path(worktree(state, checkout, revision, name))
            self.assertEqual(tree, state / name)

            # Poison 1: an extra file makes the status and contents checks fail.
            (tree / "extra.txt").write_text("poison\n")
            healed = self._heals_or_cleans(state, checkout, revision, name)
            self.assertEqual({p.name for p in healed.iterdir()}, {".git"})

            # Poison 2: the pinned revision moves on, so the tree's HEAD is wrong.
            # The old revision is already an ancestor inside source.git, so healing
            # needs no new fetch for poison 1 and the recreate path exercises the
            # fetch of revision2 for poison 2.
            (checkout / "README.md").write_text("second\n")
            git(checkout, "commit", "-am", "second")
            revision2 = git(checkout, "rev-parse", "HEAD")
            healed = self._heals_or_cleans(state, checkout, revision2, name)
            self.assertEqual(
                subprocess.run(["git", "-C", str(healed), "rev-parse", "HEAD"],
                               capture_output=True, text=True, check=True).stdout.strip(),
                revision2)

    def _heals_or_cleans(self, state, repo, revision, name):
        """The documented self-healing contract for a call onto a poisoned tree."""
        try:
            return Path(worktree(state, repo, revision, name))
        except Refused:
            self.assertFalse(
                (Path(state) / name).exists(),
                "a failed verification left the poisoned worktree on disk; the next "
                "attempt skips creation and raises the same Refused again")
            return Path(worktree(state, repo, revision, name))


class SnapshotBranchTests(unittest.TestCase):
    def test_a_named_task_branch_is_carried_into_the_snapshot(self):
        from sofa.research import referenced_branches, snapshot
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            checkout, revision = repo(root, {"README.md": "main\n"})
            branch = "sofa/task-sofa-" + "a" * 32
            git(checkout, "checkout", "-q", "-b", branch)
            (checkout / "README.md").write_text("branch change\n")
            git(checkout, "commit", "-am", "branch change")
            branch_sha = git(checkout, "rev-parse", "HEAD")
            git(checkout, "update-ref", "refs/remotes/origin/" + branch, branch_sha)
            git(checkout, "checkout", "-q", revision)

            text = f"Orphaned branch `{branch}` (commits ahead of main, no tracker record)."
            self.assertEqual(referenced_branches(checkout, text), [branch])
            self.assertEqual(referenced_branches(checkout, "sofa/task-sofa-" + "b" * 32), [])  # no such ref

            state = root / "state"
            state.mkdir()
            tree = Path(worktree(state, checkout, revision, "d" * 32))
            with snapshot(tree, revision, [branch], checkout) as source:
                history = Path(source).parent / "git"
                head = subprocess.run(["git", "--git-dir", str(history), "rev-parse",
                                       "refs/remotes/origin/" + branch],
                                      capture_output=True, text=True).stdout
                self.assertEqual(head.strip(), branch_sha)
                diff = subprocess.run(["git", "--git-dir", str(history), "--work-tree", str(source),
                                       "diff", "refs/remotes/origin/" + branch],
                                      capture_output=True, text=True).stdout
                self.assertIn("branch change", diff)

    def test_an_impl_branch_only_in_metadata_is_carried_into_the_refs(self):
        # C2 sensor: the item carries its task branch only in metadata.impl.branch. Contract for the runner
        # helper: referenced_branch_text(title, description, metadata) returns
        # title + "\n" + description + "\n" + str(carried or ""), never whole metadata. Wrong change guarded:
        # the ref text stays title+description only, so the branch is never searched and never fetched. Red
        # until the implement step adds the helper: today runner.py:563 passes title+description only.
        from sofa.research import referenced_branches, snapshot
        from sofa.runner import referenced_branch_text
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            checkout, revision = repo(root, {"README.md": "main\n"})
            branch = "sofa/task-sofa-" + "c" * 32
            git(checkout, "checkout", "-q", "-b", branch)
            (checkout / "README.md").write_text("impl change\n")
            git(checkout, "commit", "-am", "impl change")
            git(checkout, "update-ref", "refs/remotes/origin/" + branch, git(checkout, "rev-parse", "HEAD"))
            git(checkout, "checkout", "-q", revision)

            item = {"title": "Reconcile the carried task branch",
                    "description": "Diff the branch against the revision.",
                    "metadata": {"impl": {"branch": branch}}}
            text = referenced_branch_text(item["title"], item["description"], item["metadata"])
            self.assertEqual(referenced_branches(checkout, text), [branch])
            state = root / "state"
            state.mkdir()
            tree = Path(worktree(state, checkout, revision, "f" * 32))
            with snapshot(tree, revision, referenced_branches(checkout, text), checkout) as source:
                history = Path(source).parent / "git"
                diff = subprocess.run(["git", "--git-dir", str(history), "--work-tree", str(source),
                                       "diff", "refs/remotes/origin/" + branch],
                                      capture_output=True, text=True).stdout
                self.assertIn("impl change", diff)

    def test_an_impl_branch_without_an_origin_ref_fetches_nothing(self):
        # C3 sensor: the carried branch has no refs/remotes/origin ref, so referenced_branches returns []
        # and the snapshot stays revision-only with no fetch. The metadata also names an unrelated branch
        # that DOES have an origin ref: least privilege means only impl.branch is searched, so a helper
        # that encodes whole metadata would fetch that unrelated branch and fail this case.
        from sofa.research import referenced_branches, snapshot
        from sofa.runner import referenced_branch_text
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            checkout, revision = repo(root, {"README.md": "main\n"})
            git(checkout, "update-ref", "refs/remotes/origin/sofa/task-sofa-" + "e" * 32, revision)
            carried = "sofa/task-sofa-" + "d" * 32   # no origin ref for this one
            item = {"title": "Reconcile a branch outside this sandbox",
                    "description": "The ref is absent in this checkout.",
                    "metadata": {"impl": {"branch": carried}, "related": "sofa/task-sofa-" + "e" * 32}}
            text = referenced_branch_text(item["title"], item["description"], item["metadata"])
            self.assertEqual(referenced_branches(checkout, text), [])
            state = root / "state"
            state.mkdir()
            tree = Path(worktree(state, checkout, revision, "0" * 32))
            with snapshot(tree, revision, referenced_branches(checkout, text), checkout) as source:
                history = Path(source).parent / "git"
                head = subprocess.run(["git", "--git-dir", str(history), "rev-parse", "--verify", "--quiet",
                                       "refs/remotes/origin/" + carried], capture_output=True, text=True)
                self.assertNotEqual(head.returncode, 0)   # nothing fetched: snapshot is revision-only

    def test_referenced_branches_keeps_the_origin_only_filter(self):
        # C4 regression guard for the promised read-only boundary (research.py referenced_branches): only
        # refs/remotes/origin refs count. A task branch that exists only as a local ref in the operator
        # checkout is not carried, so a mutation dropping the origin/ prefix fails here.
        from sofa.research import referenced_branches
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            checkout, _revision = repo(root, {"README.md": "main\n"})
            branch = "sofa/task-sofa-" + "9" * 32
            git(checkout, "branch", branch)   # local ref only; no refs/remotes/origin ref
            text = f"Orphaned branch `{branch}` recorded with a local ref only."
            self.assertEqual(referenced_branches(checkout, text), [])

    def test_the_work_item_tracker_is_not_exposed_in_the_snapshot(self):
        # The tracker lives in the repository, so a whole-revision checkout would expose every other work item
        # and a step's source search could surface one and answer about the wrong item. The tracker is dropped;
        # the project's own configuration stays.
        from sofa.research import snapshot
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            checkout, revision = repo(root, {
                ".sofa/issues/sofa-other.md": "another work item\n",
                ".sofa/history/sofa-other.jsonl": "{}\n",
                ".sofa/sofa-native.json": '{"profile": "sofa"}\n',
                "README.md": "main\n",
            })
            state = root / "state"
            state.mkdir()
            tree = Path(worktree(state, checkout, revision, "e" * 32))
            with snapshot(tree, revision) as source:
                exposed = Path(source)
                self.assertFalse((exposed / ".sofa" / "issues").exists())
                self.assertFalse((exposed / ".sofa" / "history").exists())
                self.assertTrue((exposed / ".sofa" / "sofa-native.json").exists())
                self.assertTrue((exposed / "README.md").exists())


class DispatchCarriedRefGuard(unittest.TestCase):
    """protect-tests guards for the carried-ref task (c6 + the helper's 'when present' contract).

    test_dispatch_wires_the_carried_helper_into_referenced_branches pins that dispatch builds
    referenced_branches' second argument with the named runner helper over the item data and computes
    refs only when research is true. It fails for the named wrong changes: an inline
    title+description concat at the call site (drops the carried impl.branch, so a reconciliation
    item's snapshot fetches nothing) and an unconditional refs computation (impl.branch leaks onto
    non-research dispatch paths). test_referenced_branch_text_without_impl_branch_carries_nothing
    pins the helper's documented boundary: without an impl.branch the text is title + description
    only - no crash on a missing or non-dict impl, and no metadata content leaks into the searched
    text.
    """

    def test_dispatch_wires_the_carried_helper_into_referenced_branches(self):
        import inspect
        from sofa.runner import dispatch
        source = inspect.getsource(dispatch)
        carried = ('ref_text = (referenced_branch_text(data["title"], data["description"], data["metadata"])\n'
                   '                    if research else "")')
        self.assertIn(carried, source)
        wired = 'refs = (referenced_branches(checkout, ref_text) if research else [])'
        self.assertIn(wired, source)
        # The named-helper call is not an inline concat over data; a revert to
        # referenced_branches(checkout, data["title"] + "\n" + data["description"]) fails here.
        self.assertNotIn("referenced_branches(checkout, data[\"title\"]", source)

    def test_referenced_branch_text_without_impl_branch_carries_nothing(self):
        from sofa.runner import referenced_branch_text
        bare = "Title\nBody.\n"
        self.assertEqual(referenced_branch_text("Title", "Body.", None), bare)
        self.assertEqual(referenced_branch_text("Title", "Body.", {}), bare)
        self.assertEqual(referenced_branch_text("Title", "Body.", {"impl": "not-a-dict"}), bare)
        self.assertEqual(referenced_branch_text("Title", "Body.", {"impl": {}}), bare)
        self.assertEqual(referenced_branch_text("Title", "Body.", {"impl": {"branch": ""}}), bare)
        self.assertEqual(
            referenced_branch_text("Title", "Body.", {"impl": {"branch": "sofa/task-sofa-" + "a" * 32}}),
            "Title\nBody.\nsofa/task-sofa-" + "a" * 32)


class DispatchRefWiringTests(unittest.TestCase):
    """Call-site sensor for the carried impl.branch (c1-c3 of the carried-ref task).

    test_dispatch_passes_metadata_branch parses runner.dispatch rather than only the helper:
    the second argument of its referenced_branches call must be a Call to a runner
    module-level function, and that function, fed the item shape dispatch hands it, must
    return text holding the branch beside the title and description. An inline
    ``data["title"] + "\n" + data["description"]`` at the call site is not a Call, so the
    case fails naming the dispatch line and no carried branch reaches the snapshot.
    test_the_carrier_keeps_the_impl_branch pins the carrier body itself: the metadata
    branch survives into the appended text while title and description stay there.
    """

    BRANCH = "sofa/task-sofa-" + "a" * 32

    def _item(self):
        # Item shape dispatch receives: title, description and the tracker metadata. The branch
        # is carried under metadata.sofa.impl.branch; the flat impl map stays too so a helper
        # reading either documented location finds the same branch, never whole metadata.
        return {"id": "sofa-refwiring", "title": "Reconcile the carried task branch",
                "description": "Diff the branch against the base revision.",
                "metadata": {"sofa": {"schema_version": 1, "impl": {"branch": self.BRANCH}},
                             "impl": {"branch": self.BRANCH}}}

    def _carrier(self):
        from sofa import runner

        source = inspect.getsource(runner.dispatch)
        lines = source.splitlines()
        call = second = None
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Call):
                func = node.func
                name = func.id if isinstance(func, ast.Name) else getattr(func, "attr", None)
                if name == "referenced_branches" and len(node.args) >= 2:
                    call, second = node, node.args[1]
                    break
        self.assertIsNotNone(call, "runner.dispatch no longer calls referenced_branches with two "
                                   "arguments: the snapshot fetches no carried branch")
        index = call.lineno - 1
        excerpt = lines[index].strip() if 0 <= index < len(lines) else ""
        where = f"runner.py dispatch line {call.lineno}: {excerpt}"
        if isinstance(second, ast.Name):
            # dispatch names the carried text once so requested and fetched refs share it.
            assignments = [node for node in ast.walk(ast.parse(source))
                           if isinstance(node, ast.Assign)
                           and any(isinstance(target, ast.Name) and target.id == second.id
                                   for target in node.targets)]
            self.assertEqual(len(assignments), 1,
                             f"{where} names {second.id} without one local assignment")
            value = assignments[0].value
            self.assertIsInstance(value, ast.IfExp,
                                  f"{where} names {second.id} without the research guard")
            second = value.body
        self.assertIsInstance(second, ast.Call,
                              f"{where} passes {ast.dump(second)} as the ref text: an inline "
                              "title+description concat drops metadata.sofa.impl.branch")
        self.assertIsInstance(second.func, ast.Name,
                              f"{where} passes {ast.dump(second)}: the ref text must come from "
                              "a named runner helper, not an attribute or a lambda")
        helper = getattr(runner, second.func.id, None)
        self.assertTrue(inspect.isfunction(helper) and helper.__module__ == runner.__name__,
                        f"{where} names sofa.runner.{second.func.id}, which is not a module-level "
                        "function of sofa.runner")
        return helper

    def test_dispatch_passes_metadata_branch(self):
        carrier = self._carrier()
        item = self._item()
        text = carrier(item["title"], item["description"], item["metadata"])
        self.assertIn(self.BRANCH, text)
        self.assertIn(item["title"], text)
        self.assertIn(item["description"], text)

    def test_the_carrier_keeps_the_impl_branch(self):
        carrier = self._carrier()
        item = self._item()
        text = carrier(item["title"], item["description"], item["metadata"])
        self.assertIn(self.BRANCH, text)
        self.assertGreater(text.index(self.BRANCH), text.index(item["description"]))
        self.assertIn(item["title"], text)
        self.assertIn(item["description"], text)


class ReadMemoryTests(unittest.TestCase):
    def test_memory_call_reads_a_key_or_links(self):
        from sofa.research import memory_call
        seen = {}

        def reader(key=None, link=None):
            seen["key"], seen["link"] = key, link
            return {"note": {"key": key}} if key is not None else {"notes": [{"key": "b"}]}

        value, last = memory_call(reader, {"name": "read_memory",
                                           "arguments": json.dumps({"key": "a", "then_answer": True})})
        self.assertEqual((seen["key"], seen["link"], last, value["note"]["key"]), ("a", None, True, "a"))
        value, last = memory_call(reader, {"name": "read_memory",
                                           "arguments": json.dumps({"link": "a", "then_answer": False})})
        self.assertEqual((seen["key"], seen["link"], last), (None, "a", False))
        self.assertEqual(value["notes"][0]["key"], "b")
        for bad in ({"key": "a", "link": "b", "then_answer": True}, {"then_answer": True}, {"key": "a"},
                    {"key": "a", "then_answer": "yes"}, {"key": "  ", "then_answer": True}):
            with self.assertRaises(Refused):
                memory_call(reader, {"name": "read_memory", "arguments": json.dumps(bad)})


class LedgerMigrationReportTests(unittest.TestCase):
    def test_report_reads_old_ledger_and_ledger_migrates_error_columns(self):
        from diwan import report

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "ledger.sqlite"
            db = sqlite3.connect(path)
            try:
                db.executescript(
                    "CREATE TABLE pool(soft INTEGER,hard INTEGER,period INTEGER,paused TEXT,reset_at INTEGER);"
                    "INSERT INTO pool VALUES(1,2,1,NULL,NULL);"
                    "CREATE TABLE runs(id TEXT PRIMARY KEY,item TEXT,family TEXT,step TEXT,pin TEXT,"
                    "period INTEGER,ceiling INTEGER,tokens INTEGER,iterations INTEGER,state TEXT,"
                    "trace TEXT UNIQUE,output TEXT,report TEXT,timestamp TEXT DEFAULT CURRENT_TIMESTAMP);"
                    "CREATE TABLE requests(id TEXT PRIMARY KEY,run TEXT,route TEXT,max_input INTEGER,"
                    "max_output INTEGER,state TEXT,receipt TEXT UNIQUE,actual TEXT,input INTEGER,output INTEGER,cost INTEGER);"
                    "CREATE TABLE events(at TEXT DEFAULT CURRENT_TIMESTAMP,kind TEXT,detail TEXT);"
                    "INSERT INTO runs(id,item,step,state,trace) VALUES('run-1','item-1','implement','failed','trace-1');"
                )
                db.commit()
            finally:
                db.close()
            before = report(path)
            self.assertEqual((before["runs"][0]["error"], before["runs"][0]["error_class"]), (None, None))
            Ledger(path)
            check = sqlite3.connect(path)
            try:
                columns = {row[1] for row in check.execute("PRAGMA table_info(runs)")}
            finally:
                check.close()
            self.assertIn("error", columns)
            self.assertIn("error_class", columns)
            after = report(path)
            self.assertEqual((after["runs"][0]["error"], after["runs"][0]["error_class"]), (None, None))


def model(name, free=False):
    return dict(provider="strata" if free else "copilot", model=name, version="fixture", options={},
                input_usd_per_token=0 if free else .001, output_usd_per_token=0 if free else .002,
                max_output_tokens=100)


PRIMARY, OTHER, FREE = model("sample"), model("other"), model("local", True)


def pin(step="implement", *, ceiling=.2, item="task", routes=None, iterations=3):
    return {"item": item, "family": "parent", "step": step, "routes": routes or [PRIMARY, OTHER],
            "reserve_usd": ceiling, "tokens": 1000, "iterations": iterations}


# The shared-pool ceilings the accounting cases reserve against, named once so a fixture cannot
# drift from the pool Ledger.create(.11, .22) opens in setUp.
CEILING_11 = .11
CEILING_101 = .101
CEILING_01 = .01
CEILING_22 = .22
CEILING_10 = .10


def answer():
    return {"work_class": "enhancement", "disposition": "assessed", "evidence": "synthetic feature request",
            "retrospective": {**dict.fromkeys(FIELDS["retrospective"], "none"), "cheaper": "unsure",
                              "fit": "One category-only turn.", "cost": "Fixture response; no model inference."},
            "handover": {**dict.fromkeys(FIELDS["handover"], "none"), "done": "Produced the fixture category.",
                         "remains": "Deduplication has not run.", "next": "Run dedupe on this item.",
                         "invariants": "Do not dispatch implementation.", "assumed": "No Chufu behavior tested."}}


class FakeStore:
    """Records issue reads and typed updates for controller recovery tests."""

    def __init__(self, row):
        self.row = dict(row)
        self.reads = []
        self.updates = []

    def issue(self, iid):
        self.reads.append(iid)
        return {**self.row, "id": iid}

    def update(self, iid, *, add=(), remove=(), guard=None, set=None, metadata=None, priority=None):
        self.updates.append({"item": iid, "add": sorted(add), "remove": sorted(remove), "set": set or {}})
        return {**self.row, "id": iid}


class AccountingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "ledger.sqlite"
        self.ledger = Ledger.create(self.path, .11, .22)
        self.addCleanup(self.ledger.close)  # the reused connection holds the file until it is closed

    def spend(self, step, tin, tout, **kwargs):
        run = self.ledger.admit([pin(step, **kwargs)])
        rid = self.ledger.begin_request(run, PRIMARY, tin, tout)
        self.ledger.settle(rid, rid, PRIMARY, tin, tout)
        self.ledger.complete(run, answer())
        self.ledger.published(run)
        return run, rid

    def test_a_leaked_tool_call_in_the_final_answer_is_reasked_once(self):
        # The planner sometimes writes <tool_call><invoke name="inspect_source">… as its final text instead of
        # the required JSON; nothing in it runs. Ask once more with the refusal named rather than fail the step.
        from unittest.mock import Mock

        from sofa.gateway import _completion
        route = {**FREE, "max_output_tokens": 10000}
        run = self.ledger.admit([{**pin("define-done", routes=[route], iterations=6), "tokens": 100000}])
        calls = []
        replies = [
            ("stop", {"content": '<tool_call><invoke name="inspect_source">'
                                 '<parameter name="command">ls</parameter></invoke></tool_call>'}),
            ("stop", {"content": '{"design": "ok"}'}),
        ]

        def infer(request, route, messages, cap, **kwargs):
            calls.append([m["content"] for m in messages])
            reason, msg = replies.pop(0)
            return request, route, 1, 1, [dict(finish_reason=reason, message={"role": "assistant", **msg})]

        _request, _tin, _tout, reply = _completion(
            self.ledger, run, route, Mock(infer=infer), [{"role": "user", "content": "Define done."}],
            None, None, None, {}, time.monotonic() + 60, 0)
        self.assertEqual(reply["content"], '{"design": "ok"}')
        self.assertEqual(len(calls), 2)                     # the leaked call triggered exactly one corrective round
        self.assertTrue(any("NOT executed" in text for text in calls[1]))
        self.ledger.cancel(run, "end fixture")

    def test_a_wrong_shaped_answer_is_reasked_with_the_required_keys(self):
        # The planner answered define-done with a review-shaped object ({summary, findings}); the step needs
        # {design, criteria}. Ask again naming the missing keys instead of failing the step and parking it.
        from unittest.mock import Mock

        from sofa.gateway import _completion
        route = {**FREE, "max_output_tokens": 10000}
        run = self.ledger.admit([{**pin("define-done", routes=[route], iterations=6), "tokens": 100000}])
        calls = []
        replies = [
            ("stop", {"content": '{"summary": "wrong shape", "findings": []}'}),
            ("stop", {"content": '{"design": "ok", "criteria": []}'}),
        ]

        def infer(request, route, messages, cap, **kwargs):
            calls.append([m["content"] for m in messages])
            reason, msg = replies.pop(0)
            return request, route, 1, 1, [dict(finish_reason=reason, message={"role": "assistant", **msg})]

        schema = {"required": ["design", "criteria"],
                  "properties": {"design": {"type": "string"}, "criteria": {"type": "array"}}}
        _request, _tin, _tout, reply = _completion(
            self.ledger, run, route, Mock(infer=infer), [{"role": "user", "content": "Define done."}],
            None, None, None, {}, time.monotonic() + 60, 0, None, None, schema)
        self.assertEqual(reply["content"], '{"design": "ok", "criteria": []}')
        self.assertEqual(len(calls), 2)
        self.assertTrue(any("missing these required keys" in text and "design" in text for text in calls[1]))
        self.ledger.cancel(run, "end fixture")

    def test_a_wrong_typed_answer_is_reasked(self):
        # The retry used `design` as an object where the step expects a string; name the wrong type and re-ask.
        from unittest.mock import Mock

        from sofa.gateway import _completion
        route = {**FREE, "max_output_tokens": 10000}
        run = self.ledger.admit([{**pin("define-done", routes=[route], iterations=6), "tokens": 100000}])
        calls = []
        replies = [
            ("stop", {"content": '{"design": {"scope": "x"}, "criteria": []}'}),
            ("stop", {"content": '{"design": "text", "criteria": []}'}),
        ]

        def infer(request, route, messages, cap, **kwargs):
            calls.append([m["content"] for m in messages])
            reason, msg = replies.pop(0)
            return request, route, 1, 1, [dict(finish_reason=reason, message={"role": "assistant", **msg})]

        schema = {"required": ["design", "criteria"],
                  "properties": {"design": {"type": "string"}, "criteria": {"type": "array"}}}
        _request, _tin, _tout, reply = _completion(
            self.ledger, run, route, Mock(infer=infer), [{"role": "user", "content": "Define done."}],
            None, None, None, {}, time.monotonic() + 60, 0, None, None, schema)
        self.assertEqual(reply["content"], '{"design": "text", "criteria": []}')
        self.assertEqual(len(calls), 2)
        self.assertTrue(any("wrong value type" in text for text in calls[1]))
        self.ledger.cancel(run, "end fixture")

    def test_a_rejected_field_is_reasked_via_the_step_validator(self):
        # The reply had the right keys and types but a nested value the step's validator rejects
        # (retrospective.cheaper); the loop runs that validator in-context and re-asks with the reason.
        from unittest.mock import Mock

        from sofa.gateway import _completion
        route = {**FREE, "max_output_tokens": 10000}
        run = self.ledger.admit([{**pin("define-done", routes=[route], iterations=6), "tokens": 100000}])
        calls = []
        replies = [("stop", {"content": '{"design": "d", "criteria": []}'}),
                   ("stop", {"content": '{"design": "d", "criteria": []}'})]

        def infer(request, route, messages, cap, **kwargs):
            calls.append([m["content"] for m in messages])
            reason, msg = replies.pop(0)
            return request, route, 1, 1, [dict(finish_reason=reason, message={"role": "assistant", **msg})]

        ran = []

        def validate(text):
            ran.append(text)
            if len(ran) == 1:
                raise ValueError("invalid retrospective.cheaper: expected one of yes, no, unsure")
            return {"ok": True}

        schema = {"required": ["design", "criteria"],
                  "properties": {"design": {"type": "string"}, "criteria": {"type": "array"}}}
        _request, _tin, _tout, reply = _completion(
            self.ledger, run, route, Mock(infer=infer), [{"role": "user", "content": "Define done."}],
            None, None, None, {}, time.monotonic() + 60, 0, None, None, schema, validate)
        self.assertEqual(len(calls), 2)
        self.assertTrue(any("was rejected" in text and "retrospective.cheaper" in text for text in calls[1]))
        self.ledger.cancel(run, "end fixture")

    def test_soft_limit_admit_sets_the_soft_limit_event(self):
        # Both reserves are offered together: the .11 one is refused, the .10 one fits under the hard
        # ceiling and, because the pool is already past its soft ceiling, records a soft-limit event.
        self.spend("diagnostic-coverage", 60, 30)  # .12 settled, leaves .10 of the hard ceiling
        run = self.ledger.admit([pin(ceiling=CEILING_11),
                                 pin("implement", ceiling=CEILING_10, item="fits")])
        self.assertEqual(self.ledger.get(run)["item"], "fits",
                         msg="the .10 reserve must be the one admitted beside the refused .11 reserve")
        with self.ledger.transaction() as db:
            fit = db.execute("SELECT id FROM runs WHERE item='fits'").fetchone()[0]
            self.assertTrue(db.execute("SELECT 1 FROM events WHERE kind='soft-limit'").fetchone(),
                            msg="an admit past the soft ceiling must record a soft-limit event")
        self.ledger.cancel(fit, "fixture stops before claim")

    def test_cancel_then_a_larger_reserve_refuses_budget_exhausted(self):
        # A cancelled claim does not free the spend it already settled: the next reserve over the hard
        # ceiling is refused, not admitted against a released reservation.
        self.spend("diagnostic-coverage", 60, 30)  # .12 settled
        self.ledger.admit([pin(ceiling=CEILING_11), pin("implement", ceiling=CEILING_10, item="fits")])
        with self.ledger.transaction() as db:
            fit = db.execute("SELECT id FROM runs WHERE item='fits'").fetchone()[0]
        self.ledger.cancel(fit, "fixture stops before claim")
        with self.assertRaises(Refused, msg="a reserve over the hard ceiling must be refused") as refused:
            self.ledger.admit([pin("implement", ceiling=CEILING_101)])
        self.assertIn("budget-exhausted", str(refused.exception),
                      msg="the refusal must name budget-exhausted")

    def test_a_reopened_ledger_keeps_the_refusal(self):
        # The spend and the soft-limit crossing survive a fresh Ledger over the same file, so the
        # reopened pool still refuses the next reserve.
        self.spend("diagnostic-coverage", 60, 30)  # .12 settled
        self.ledger.admit([pin(ceiling=CEILING_11), pin("implement", ceiling=CEILING_10, item="fits")])
        with self.ledger.transaction() as db:
            fit = db.execute("SELECT id FROM runs WHERE item='fits'").fetchone()[0]
        self.ledger.cancel(fit, "fixture stops before claim")
        with self.assertRaises(Refused, msg="the exhausted pool must refuse the next reserve"):
            self.ledger.admit([pin("implement", ceiling=CEILING_101)])
        reopened = Ledger(self.path)
        self.addCleanup(reopened.close)
        with self.assertRaises(Refused, msg="a reopened ledger must keep the refusal") as refused:
            reopened.admit([pin(ceiling=CEILING_01)])
        self.assertIn("budget-exhausted", str(refused.exception),
                      msg="the reopened refusal must name budget-exhausted")

    def test_a_paused_pool_refuses_resume_with_waiting(self):
        # A pause with a reset still ahead holds: a bare resume cannot lift it.
        self.ledger.pause("budget-exhausted", int(time.time()) + 3600)
        with self.assertRaises(Refused, msg="a bare resume must not lift a live pause") as refused:
            self.ledger.resume()
        self.assertIn("waiting", str(refused.exception), msg="the refusal must name the waiting pause")

    def test_manual_resume_keeps_the_settled_spend(self):
        # An operator resume lifts the pause without crediting the spend back: the same reserve is
        # still refused.
        self.spend("diagnostic-coverage", 60, 30)  # .12 settled
        self.ledger.pause("budget-exhausted", int(time.time()) + 3600)
        self.ledger.resume(operator="test operator")
        with self.assertRaises(Refused, msg="a manual resume must not wipe the settled spend") as refused:
            self.ledger.admit([pin(ceiling=CEILING_11)])
        self.assertIn("budget-exhausted", str(refused.exception),
                      msg="the refusal after a manual resume must name budget-exhausted")

    def test_an_expired_pause_resumes_and_admits_again(self):
        # The pool carries .12 counted spend; only an expired pause whose resume credits that spend
        # can admit the full CEILING_22 reserve afterward.
        self.spend("diagnostic-coverage", 60, 30)  # .12 settled
        when = int(time.time()) + 1
        self.ledger.pause("budget-exhausted", when)
        with patch("diwan.time.time", return_value=when):
            self.ledger.resume()
        self.assertTrue(self.ledger.admit([pin(ceiling=CEILING_22)]),
                        msg="an expired pause resume must clear counted spend and admit the full ceiling")

    def test_strata_contention_and_independent_counters(self):
        row = pin("implement", ceiling=0, routes=[FREE], iterations=1)

        def offer(_):
            try:
                return Ledger(self.path).admit([row])
            except Refused as exc:
                self.assertIn("already has an active run", str(exc))
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            a, b = pool.map(offer, range(2))
        self.assertNotEqual(bool(a), bool(b))
        run = a or b
        request = self.ledger.begin_request(run, FREE, 12, 8)
        self.ledger.settle(request, "local-1", FREE, 10, 6)
        with self.assertRaisesRegex(Refused, "iteration limit"):
            self.ledger.begin_request(run, FREE, 1, 1)
        self.ledger.correction("task", "redo", 1)
        self.ledger.correction("task", "redo", 1)
        with self.assertRaisesRegex(Refused, "correction limit"):
            self.ledger.correction("task", "different", 1)
        self.ledger.complete(run, answer())
        self.ledger.published(run)
        another = self.ledger.admit([row])
        self.assertTrue(self.ledger.begin_request(another, FREE, 1, 1))
        q, = self.ledger.usage(run)
        self.assertEqual((q["input"], q["output"], q["cost"]), (10, 6, 0))

    def test_pool_admission_excludes_same_model_same_issue_and_non_pool_runs(self):
        extra = dict(FREE, provider="openrouter", model="fixture:free", options={"deployment": "test"})
        def candidate(item, route):
            return {**pin("separate-defects", item=item, ceiling=0, routes=[route]), "version": "fixture",
                    "process": "internal-intake", "claim_actor": PROJECT_ACTOR, "classifier_slot": route["model"]}
        a, b = candidate("a", FREE), candidate("b", extra)
        with concurrent.futures.ThreadPoolExecutor(2) as pool:
            left, right = pool.map(lambda p: Ledger(self.path).admit([p]), (a, b))
        # A second run on the same item, and a second run on the same active classifier slot, are refused.
        with self.assertRaisesRegex(Refused, "already has an active run"):
            self.ledger.admit([candidate("a", extra)])
        with self.assertRaisesRegex(Refused, "classification slot occupied"):
            self.ledger.admit([candidate("c", FREE)])
        # A non-pooled run on a fresh item is admitted: concurrency is per item, not one global slot.
        self.assertTrue(self.ledger.admit([pin("separate-defects", item="d", ceiling=0)]))
        self.ledger.cancel(right, "finish one worker")
        for bad in (dict(b, step="implement"), dict(b, reserve_usd=.01), dict(b, claim_actor="elsewhere")):
            with self.assertRaisesRegex(Refused, "invalid project classification slot"):
                self.ledger.admit([bad])
        self.assertTrue(self.ledger.admit([candidate("c", extra)]))
        self.assertEqual(self.ledger.get(left)["state"], "reserved")

    def test_actual_identity_and_independence_on_fallback(self):
        self.spend("implement", 10, 10, ceiling=.1)
        variant = {**PRIMARY, "options": {"effort": "high"}}
        for step in ("define-done", "verify-done", "adversarial-review"):
            run = self.ledger.admit([pin(step, routes=[OTHER, variant], ceiling=.1)])
            self.ledger.not_sent(self.ledger.begin_request(run, OTHER, 10, 10))
            with self.assertRaisesRegex(Refused, "independence"):
                self.ledger.begin_request(run, variant, 10, 10)
            self.ledger.cancel(run, "no independent fallback")
        run = self.ledger.admit([pin("verify-quality", ceiling=.1)])
        request = self.ledger.begin_request(run, OTHER, 10, 10)
        with self.assertRaisesRegex(Refused, "charged actuals"):
            self.ledger.settle(request, "wrong-deployment", PRIMARY, 10, 5)
        q, = self.ledger.usage(run)
        self.assertEqual((json.loads(q["actual"]), q["cost"]), (identity(PRIMARY), units(.020)))
        with self.assertRaisesRegex(Refused, "conflicting completion"):
            self.ledger.complete(run, answer())

    def test_latest_define_done_supersedes_the_old_independence_reference(self):
        # Recovering a task onto the verifier route reruns define-done with a different model; the older
        # implementer-model define-done must not block the later independent implement attempt.
        for route in (PRIMARY, OTHER):
            run = self.ledger.admit([pin("define-done", routes=[route], ceiling=.1)])
            request = self.ledger.begin_request(run, route, 10, 10)
            self.ledger.settle(request, request, route, 10, 10)
            self.ledger.complete(run, answer())
            self.ledger.published(run)
        run = self.ledger.admit([pin("implement", routes=[PRIMARY], ceiling=.1)])
        self.ledger.not_sent(self.ledger.begin_request(run, PRIMARY, 10, 10))
        self.ledger.cancel(run, "end fixture")
        run = self.ledger.admit([pin("implement", routes=[OTHER], ceiling=.1)])
        with self.assertRaisesRegex(Refused, "independence"):
            self.ledger.begin_request(run, OTHER, 10, 10)
        self.ledger.cancel(run, "end fixture")

    def test_replay_and_uncertain_or_missing_meter(self):
        run, req = self.spend("rework", 10, 5, ceiling=.1)
        ledger = Ledger(self.path)
        ledger.settle(req, req, PRIMARY, 10, 5)
        ledger.complete(run, answer())
        with self.assertRaisesRegex(Refused, "conflicting receipt"):
            ledger.settle(req, req, PRIMARY, 10, 6)
        with self.assertRaisesRegex(Refused, "conflicting completion"):
            ledger.complete(run, {"different": True})
        self.assertEqual(len(ledger.usage(run)), 1)
        run = ledger.admit([pin(ceiling=.1)])
        ledger.begin_request(run, PRIMARY, 5, 5)
        with self.assertRaisesRegex(Refused, "unreconciled"):
            ledger.cancel(run, "unknown response after crash")
        with self.assertRaisesRegex(Refused, "unreconciled"):
            Ledger(self.path).admit([pin(ceiling=.1)])
        self.ledger.close()   # the reused connection holds the file; release it before deleting it
        ledger.close()
        self.path.unlink()
        with self.assertRaises(sqlite3.OperationalError):
            Ledger(self.path).admit([pin()])
        self.assertFalse(self.path.exists())

    def test_a_reconciled_pause_clears_without_a_relaunch(self):
        self.ledger.pause("unreconciled provider request")
        self.assertEqual(self.ledger.paused_reason(), "unreconciled provider request")
        self.assertTrue(self.ledger.clear_reconciled_pause())      # no pending request: reconciled
        self.assertIsNone(self.ledger.paused_reason())
        self.assertFalse(self.ledger.clear_reconciled_pause())     # nothing left to clear

    def test_a_pause_with_a_pending_request_is_not_cleared(self):
        run = self.ledger.admit([pin(ceiling=.1)])
        self.ledger.begin_request(run, PRIMARY, 5, 5)
        self.ledger.pause("unreconciled provider request")
        self.assertFalse(self.ledger.clear_reconciled_pause())     # the spend is still unknown
        self.assertEqual(self.ledger.paused_reason(), "unreconciled provider request")

    def test_clear_leaves_a_different_pause_alone(self):
        self.ledger.pause("budget-exhausted")
        self.assertFalse(self.ledger.clear_reconciled_pause())
        self.assertEqual(self.ledger.paused_reason(), "budget-exhausted")

    def test_structured_output_required(self):
        value = answer()
        bundle = {"classes": ["enhancement"], "dispositions": ["assessed"]}
        self.assertEqual(result(json.dumps(value), bundle), value)
        self.assertEqual(result("```json\n" + json.dumps(value, indent=2) + "\n```\n", bundle), value)
        # A raw control character inside a string (a model writing a multi-line file body) must not fail the
        # step: parse with strict=False rather than refusing a reply whose structure is otherwise valid.
        multiline = answer()
        multiline["evidence"] = "first line\nsecond line"
        raw = json.dumps(multiline).replace("first line\\nsecond line", "first line\nsecond line")
        self.assertEqual(result(raw, bundle)["evidence"], "first line\nsecond line")
        for text in ("private prose instead of a classification", "[]", "Here it is:\n```json\n{}\n```",
                     "```json\n{}\n``` and more"):
            with self.subTest(text=text), self.assertRaisesRegex(ValueError, "separate-defects: .*JSON object") as err:
                result(text, bundle)
            self.assertNotIn(text, str(err.exception))
        with self.assertRaisesRegex(ValueError, "tool-call markup as final text"):
            result("<tool_call><function=read>some path</function></tool_call>", bundle)
        # The provider sometimes emits the plural wrapper with a hallucinated tool; match the marker prefix.
        with self.assertRaisesRegex(ValueError, "tool-call markup as final text"):
            result("<tool_calls>\n<invoke name=\"bash\">\n<parameter name=\"command\">ls</parameter>\n</invoke>",
                   bundle)
        # DeepSeek leaks its native <|DSML| ... | ... |> markers as final text, bars sometimes fullwidth.
        with self.assertRaisesRegex(ValueError, "tool-call markup as final text"):
            result("<\uff5cDSML\uff5c calls>\n<\uff5cDSML\uff5c invoke name=\"inspect_source\">", bundle)
        with self.assertRaisesRegex(ValueError, "tool-call markup as final text"):
            result("<|DSML| invoke name=\"inspect_source\">", bundle)
        # A classifier that pluralizes its evidence must not be refused on the field's shape.
        listed = {**answer(), "evidence": ["branch intent landed on main", "  ", "not the same work"]}
        self.assertEqual(result(json.dumps(listed), bundle)["evidence"],
                         "branch intent landed on main\nnot the same work")
        value["handover"].pop("verified")
        # Non-load-bearing report fields are normalized, never a reason to fail the step.
        self.assertEqual(result(json.dumps(value), bundle)["handover"]["verified"], "none")

    def test_reporting_blocks_accept_extra_fields_and_blank_free_text(self):
        value = answer()
        value["handover"].update(invariants_note={"unused": True}, decided=" \n")
        value["retrospective"].update(notes="", extra="context")
        bundle = {"classes": ["enhancement"], "dispositions": ["assessed", "clarification-needed"]}
        self.assertEqual(result(json.dumps(value), bundle), answer())
        nested = answer()
        nested["handover"]["decided"] = ["chose A", "not B"]
        self.assertEqual(result(json.dumps(nested), bundle)["handover"]["decided"], "chose A\nnot B")
        for block, key, invalid in (("handover", "verified", None), ("retrospective", "notes", 7)):
            with self.subTest(key=key):
                malformed = answer()
                malformed[block][key] = invalid
                self.assertEqual(result(json.dumps(malformed), bundle)[block][key], "none")
        # An off-contract enum (a rating slip) is coerced to the unknown-safe member, not refused.
        coerced = answer()
        coerced["retrospective"]["cheaper"] = ""
        self.assertEqual(result(json.dumps(coerced), bundle)["retrospective"]["cheaper"], "unsure")
        value.update(disposition="clarification-needed")
        value["handover"]["next"] = ""
        # A missing deciding question for clarification-needed is a load-bearing contract failure.
        with self.assertRaisesRegex(ValueError, "clarification-needed requires"):
            result(json.dumps(value), bundle)
        value["handover"]["next"] = "choose scope A or B"
        value["evidence"] = " "
        with self.assertRaisesRegex(ValueError, "invalid category"):
            result(json.dumps(value), bundle)

    def test_controller_reports_completed_after_replaying_publication(self):
        from contextlib import nullcontext
        from unittest.mock import Mock
        from sofa.controller import Controller, Worker

        repo = self.path.parent
        ledger = Ledger.create(repo/"ledger.db", .11, .22)
        run = ledger.admit([{**pin(routes=[FREE], ceiling=0), "claim_actor": PROJECT_ACTOR, "process": "fixture"}])
        rid = ledger.begin_request(run, FREE, 10, 10)
        ledger.settle(rid, rid, FREE, 2, 1)
        ledger.complete(run, answer())
        name, path = "fixture.implement", repo/"step.jsonl"
        controller = Controller(repo, {}, {name: {"queue": "fixture"}})
        worker = Worker(dict(step=name, issue="task", step_log=str(path)), 0, [])
        controller.workers["task"] = worker
        store = Mock()
        store.issue.return_value = {"status": "in_progress", "assignee": PROJECT_ACTOR}
        with (patch("sofa.controller.state_dir", return_value=repo),
              patch("sofa.controller.ledger_path", return_value=repo/"ledger.db"),
              patch("sofa.project.serving", return_value=nullcontext(store)),
              patch("sofa.project_planner.LocalTraces"), patch("sofa.controller.activity") as activity):
            controller.finish(worker, "worker exited before publication was acknowledged")
        self.assertEqual(ledger.get(run)["state"], "done")
        self.assertEqual([c.args[0] for c in activity.call_args_list], ["step.publication_replayed", "step.completed"])
        self.assertEqual(json.loads(path.read_text())["event"], "step.completed")

    def test_pool_recovery_does_not_retire_a_live_peer(self):
        from sofa.controller import recover_planning_attempt

        repo = self.path.parent
        ledger = Ledger.create(repo/"ledger.db", 1, 1)
        name = "internal-intake.separate-defects"
        def reserve(item, model_route):
            return ledger.admit([{**pin("separate-defects", item=item, ceiling=0, routes=[model_route]),
                                  "claim_actor": PROJECT_ACTOR, "classifier_slot": model_route["model"],
                                  "process": "internal-intake", "version": "test"}])
        a = reserve("first", FREE)
        extra = dict(FREE, provider="openrouter", model="fixture:free", options={"deployment": "test"})
        b = reserve("second", extra)
        ledger.begin_request(a, FREE, 4, 4)
        ledger.begin_request(b, extra, 4, 4)
        fake = FakeStore({"status": "in_progress", "assignee": PROJECT_ACTOR})
        with (patch("sofa.controller.state_dir", return_value=repo),
              patch("sofa.controller.ledger_path", return_value=repo/"ledger.db"),
              patch("sofa.controller.activity"), patch("sofa.controller._store", lambda r: fake)):
            recover_planning_attempt(repo, {}, {name: {"queue": "fixture"}}, active=("second", name))
            self.assertEqual(set(fake.reads), {"second"})
        self.assertEqual((ledger.get(a)["state"], ledger.usage(a)[0]["state"]), ("reserved", "pending"))
        self.assertEqual((ledger.get(b)["state"], ledger.usage(b)[0]["state"]), ("failed", "interrupted"))

    def test_transient_429_defers_without_charging_a_retry(self):
        from urllib.error import HTTPError
        from sofa.controller import recover_planning_attempt
        from sofa.gateway import NotDispatched
        from diwan import MODEL_UNAVAILABLE
        from sofa.project_planner import StaticModel

        repo = self.path.parent
        ledger = Ledger.create(repo/"ledger.db", 1, 1)
        name = "internal-intake.separate-defects"
        extra = dict(FREE, provider="openrouter", model="fixture:free", options={"deployment": "test"})
        run = ledger.admit([{**pin("separate-defects", item="deferred", ceiling=0, routes=[extra]),
                             "claim_actor": PROJECT_ACTOR, "classifier_slot": extra["model"],
                             "process": "internal-intake", "version": "test"}])
        # HTTP 429 is a refusal before inference: the planner raises NotDispatched, the ledger keeps the
        # reservation with a MODEL_UNAVAILABLE report, and the controller defers the issue without charging
        # the item a retry. This case asserts the 429 path only; the 401/403/404 NotDispatched branch in
        # StaticModel.infer is out of scope here and is recorded as an open question for Ask a Human.
        # The label assertions below fail when the `if blocker and not forced:` defer branch in
        # sofa/controller.py is disabled, so they pin that branch instead of passing vacuously.
        refusal = HTTPError("http://fixture", 429, "Too Many Requests", {}, None)
        model = StaticModel(dict(base="http://127.0.0.1:4700/v1", model=extra["model"], deployment="test",
                                 timeout=5))
        with patch("sofa.project_planner.local_json", side_effect=refusal):
            with self.assertRaisesRegex(NotDispatched, "HTTP 429.*no inference"):
                model.infer("request", extra, [], None)
        ledger.defer_local_attempt(run, refusal)
        self.assertEqual(ledger.get(run)["state"], "reserved")
        self.assertTrue(ledger.get(run)["report"].startswith(MODEL_UNAVAILABLE))
        fake = FakeStore({"status": "in_progress", "assignee": PROJECT_ACTOR, "labels": []})
        with (patch("sofa.controller.state_dir", return_value=repo),
              patch("sofa.controller.ledger_path", return_value=repo/"ledger.db"),
              patch("sofa.controller.activity"), patch("sofa.controller._store", lambda r: fake)):
            self.assertEqual(recover_planning_attempt(repo, {}, {name: {"queue": "fixture"}},
                                                      active=("deferred", name)),
                             ("step.deferred", MODEL_UNAVAILABLE + str(refusal)))
        update, = fake.updates
        self.assertEqual(update["item"], "deferred")  # the issue id this controller recovers
        self.assertEqual(update["add"], ["sofa:deferred:" + name + ":1"])
        self.assertEqual(update["remove"], [])  # no stale sofa:retry or sofa:deferred label to rewrite
        self.assertFalse(any(value.startswith("sofa:retry:") or value == "sofa:needs-inspection"
                             for value in update["add"] + update["remove"]))
        note = update["set"]["notes"]
        self.assertIn("Planning paused:", note)
        self.assertIn("deferred 1;", note)
        self.assertIn("no retry charged", note)
        self.assertNotIn("attempt 1/", note)
        self.assertEqual((ledger.get(run)["state"], ledger.usage(run)), ("failed", []))

    def test_defer_branch_keeps_a_transient_refusal_off_the_retry_counter(self):
        # C3 sensor, separately named so the inventory carries it: this case fails when the guard
        # `if blocker and not forced:` in sofa/controller.py recover_planning_attempt is changed to
        # `if False:`, because the mutation reports `sofa:retry:...:1` and drops ``sofa:deferred:...:1``.
        # It pins the defer branch only; non-429 NotDispatched paths are not asserted here.
        from urllib.error import HTTPError
        from sofa.controller import recover_planning_attempt
        from diwan import MODEL_UNAVAILABLE

        repo = self.path.parent
        ledger = Ledger.create(repo/"ledger.db", 1, 1)
        name = "internal-intake.separate-defects"
        extra = dict(FREE, provider="openrouter", model="fixture:free", options={"deployment": "test"})
        run = ledger.admit([{**pin("separate-defects", item="refused", ceiling=0, routes=[extra]),
                             "claim_actor": PROJECT_ACTOR, "classifier_slot": extra["model"],
                             "process": "internal-intake", "version": "test"}])
        ledger.defer_local_attempt(run, HTTPError("http://fixture", 429, "Too Many Requests", {}, None))
        blocked = ledger.get(run)["report"]
        self.assertTrue(blocked.startswith(MODEL_UNAVAILABLE))
        fake = FakeStore({"status": "in_progress", "assignee": PROJECT_ACTOR, "labels": []})
        with (patch("sofa.controller.state_dir", return_value=repo),
              patch("sofa.controller.ledger_path", return_value=repo/"ledger.db"),
              patch("sofa.controller.activity"), patch("sofa.controller._store", lambda r: fake)):
            outcome = recover_planning_attempt(repo, {}, {name: {"queue": "fixture"}}, active=("refused", name))
        self.assertEqual(outcome, ("step.deferred", blocked))
        update, = fake.updates
        self.assertEqual(update["add"], ["sofa:deferred:" + name + ":1"])
        self.assertEqual(update["remove"], [])
        self.assertFalse(any(value.startswith("sofa:retry:") or value == "sofa:needs-inspection"
                             for value in update["add"] + update["remove"]))
        # Under the mutation `if blocker and not forced:` -> `if False:` the code reaches failed_issue, so
        # these two assertions also fail: the update targets a retry label and an "attempt 1/3" note.
        self.assertEqual(update["item"], "refused")  # the issue id this controller recovers
        note = update["set"]["notes"]
        self.assertIn("deferred 1;", note)
        self.assertIn("no retry charged", note)
        self.assertNotIn("attempt 1/", note)

    def test_a_near_done_planning_failure_routes_through_the_failure_policy(self):
        # C9 sensor: a late-stage planning attempt that fails on work evidence is not held
        # flat. recover_planning_attempt must compute the attempt's progress and hand the
        # failure reason to the failure policy decide; the policy's near-done decision
        # releases the item without sofa:needs-inspection and without a sofa:retry label,
        # so the boosted rerun replaces the MAX_ATTEMPTS hold. The spy delegates to the
        # real policy, so the case pins both the wiring (the reason reaching decide) and
        # the not-held-flat outcome; disabling the call or re-failing the near-done
        # attempt through failed_issue reds this case.
        from sofa import failure, failure_policy
        from sofa.controller import MAX_ATTEMPTS, recover_planning_attempt

        repo = self.path.parent
        ledger = Ledger.create(repo/"ledger.db", 1, 1)
        name = "imported-refactoring.plan-tasks"
        run = ledger.admit([{**pin("plan-tasks", item="near-done", ceiling=0, routes=[FREE]),
                             "claim_actor": PROJECT_ACTOR,
                             "process": "imported-refactoring", "version": "test"}])
        ledger.begin_request(run, FREE, 4, 4)
        reason = "check-build failed: the merged sensor reported a gap"
        seen = []

        def spy(*args, **kwargs):
            seen.append((args, kwargs))
            return {"action": "rerun", "progress": "near-done"}

        fake = FakeStore({"status": "in_progress", "assignee": PROJECT_ACTOR,
                          "labels": ["sofa:needs-inspection", "sofa:retry:" + name + ":1",
                                     "sofa:deferred:" + name + ":1"]})
        with (patch("sofa.controller.state_dir", return_value=repo),
              patch("sofa.controller.ledger_path", return_value=repo/"ledger.db"),
              patch("sofa.controller.activity"), patch("sofa.controller._store", lambda r: fake),
              patch.object(failure_policy, "decide", spy)):
            recover_planning_attempt(repo, {}, {name: {"queue": "fixture"}},
                                     active=("near-done", name), reason=reason)
        self.assertTrue(seen, "the planning failure reason never reached the failure policy")
        args, kwargs = seen[0]
        self.assertEqual(args, ())                     # keyword-only: no positional reason
        self.assertEqual(kwargs["error_class"], failure.classify(reason))
        self.assertEqual(kwargs["progress"], 1)        # near done, not a flat retry
        # The row carries one prior deferral, so the policy sees attempt 2 of MAX_ATTEMPTS rather
        # than a first attempt forever: a stateless decide() that always saw attempt 1 would answer
        # the boosted rerun on every cycle and never reach the release bound.
        self.assertAlmostEqual(kwargs["usage_fraction"], 1 / MAX_ATTEMPTS)
        self.assertEqual(kwargs["attempt"], 2)
        self.assertEqual(kwargs["retry"], {"reason": reason})
        update, = fake.updates
        self.assertEqual(update["set"]["status"], "open")
        self.assertIsNone(update["set"]["assignee"])
        self.assertIn("released for a fresh attempt", update["set"]["notes"])
        for label in ("sofa:needs-inspection", "sofa:retry:" + name + ":1",
                      "sofa:deferred:" + name + ":1"):
            self.assertIn(label, update["remove"])
        rerun = [label for label in update["add"] if label.startswith("sofa:planning-rerun:" + name + ":")]
        self.assertEqual(len(rerun), 1)
        self.assertFalse(any("sofa:needs-inspection" in update["add"] or
                             any(label.startswith("sofa:retry:") for label in update["add"])
                             for update in fake.updates),
                         "a near-done planning attempt was held flat")

    def test_a_not_started_planning_failure_defers_without_a_retry(self):
        from sofa import failure, failure_policy
        from sofa.controller import recover_planning_attempt

        repo = self.path.parent
        ledger = Ledger.create(repo/"ledger.db", 1, 1)
        name = "imported-refactoring.plan-tasks"
        run = ledger.admit([{**pin("plan-tasks", item="not-started", ceiling=0, routes=[FREE]),
                             "claim_actor": PROJECT_ACTOR,
                             "process": "imported-refactoring", "version": "test"}])
        ledger.begin_request(run, FREE, 4, 4)
        reason = "NotDispatched: unreconciled provider request"
        seen = []

        def spy(*args, **kwargs):
            seen.append((args, kwargs))
            return {"action": "retry", "delay": 30}

        fake = FakeStore({"status": "in_progress", "assignee": PROJECT_ACTOR, "labels": []})
        with (patch("sofa.controller.state_dir", return_value=repo),
              patch("sofa.controller.ledger_path", return_value=repo/"ledger.db"),
              patch("sofa.controller.activity"), patch("sofa.controller._store", lambda r: fake),
              patch.object(failure_policy, "decide", spy)):
            recover_planning_attempt(repo, {}, {name: {"queue": "fixture"}},
                                     active=("not-started", name), reason=reason)
        self.assertTrue(seen, "the planning failure reason never reached the failure policy")
        args, kwargs = seen[0]
        self.assertEqual(args, ())
        self.assertEqual(kwargs["error_class"], failure.classify(reason))
        self.assertEqual(kwargs["progress"], 0)
        self.assertIsNone(kwargs["usage_fraction"])
        self.assertEqual(kwargs["retry"], {"reason": reason})
        update, = fake.updates
        self.assertEqual(update["add"], ["sofa:deferred:" + name + ":1"])
        self.assertFalse(any(label.startswith("sofa:retry:") for label in update["add"]))
        self.assertIn("no retry charged", update["set"]["notes"])
        # The policy's retry answer carries a delay; it reaches the row's note, so the pacing the
        # answer names is not dropped into a decision object the next dispatch never reads.
        self.assertIn("delay: 30", update["set"]["notes"])

    def test_a_not_started_planning_failure_fails_when_the_policy_holds(self):
        from sofa import failure_policy
        from sofa.controller import recover_planning_attempt

        repo = self.path.parent
        ledger = Ledger.create(repo/"ledger.db", 1, 1)
        name = "imported-refactoring.plan-tasks"
        run = ledger.admit([{**pin("plan-tasks", item="not-started-hold", ceiling=0, routes=[FREE]),
                             "claim_actor": PROJECT_ACTOR,
                             "process": "imported-refactoring", "version": "test"}])
        ledger.begin_request(run, FREE, 4, 4)
        fake = FakeStore({"status": "in_progress", "assignee": PROJECT_ACTOR, "labels": []})
        with (patch("sofa.controller.state_dir", return_value=repo),
              patch("sofa.controller.ledger_path", return_value=repo/"ledger.db"),
              patch("sofa.controller.activity"), patch("sofa.controller._store", lambda r: fake),
              patch.object(failure_policy, "decide", lambda **kwargs: {"action": "hold"})):
            recover_planning_attempt(repo, {}, {name: {"queue": "fixture"}},
                                     active=("not-started-hold", name),
                                     reason="NotDispatched: unreconciled provider request")
        update, = fake.updates
        self.assertIn("sofa:retry:" + name + ":1", update["add"])
        self.assertNotIn("sofa:needs-inspection", update["add"])

    def test_a_near_done_release_parks_at_the_attempt_bound(self):
        from sofa import failure_policy
        from sofa.controller import recover_planning_attempt

        repo = self.path.parent
        ledger = Ledger.create(repo/"ledger.db", 1, 1)
        name = "imported-refactoring.plan-tasks"
        run = ledger.admit([{**pin("plan-tasks", item="near-done-bound", ceiling=0, routes=[FREE]),
                             "claim_actor": PROJECT_ACTOR,
                             "process": "imported-refactoring", "version": "test"}])
        ledger.begin_request(run, FREE, 4, 4)
        fake = FakeStore({"status": "in_progress", "assignee": PROJECT_ACTOR,
                          "labels": ["sofa:planning-rerun:" + name + ":3"]})
        with (patch("sofa.controller.state_dir", return_value=repo),
              patch("sofa.controller.ledger_path", return_value=repo/"ledger.db"),
              patch("sofa.controller.activity"), patch("sofa.controller._store", lambda r: fake),
              patch.object(failure_policy, "decide", lambda **kwargs: {"action": "rerun"})):
            recover_planning_attempt(repo, {}, {name: {"queue": "fixture"}},
                                     active=("near-done-bound", name),
                                     reason="check-build failed: the merged sensor reported a gap")
        update, = fake.updates
        self.assertIn("sofa:retry:" + name + ":1", update["add"])
        self.assertFalse(any(label.startswith("sofa:planning-rerun:") for label in update["add"]))

    def test_a_near_done_planning_failure_parks_when_the_policy_holds(self):
        from sofa import failure_policy
        from sofa.controller import recover_planning_attempt

        repo = self.path.parent
        ledger = Ledger.create(repo / 'ledger.db', 1, 1)
        name = 'imported-refactoring.plan-tasks'
        run = ledger.admit([{**pin('plan-tasks', item='near-done-hold', ceiling=0, routes=[FREE]),
                             'claim_actor': PROJECT_ACTOR,
                             'process': 'imported-refactoring', 'version': 'test'}])
        ledger.begin_request(run, FREE, 4, 4)
        fake = FakeStore({'status': 'in_progress', 'assignee': PROJECT_ACTOR, 'labels': []})
        with (patch('sofa.controller.state_dir', return_value=repo),
              patch('sofa.controller.ledger_path', return_value=repo / 'ledger.db'),
              patch('sofa.controller.activity'), patch('sofa.controller._store', lambda r: fake),
              patch.object(failure_policy, 'decide', lambda **kwargs: {'action': 'hold'})):
            recover_planning_attempt(repo, {}, {name: {'queue': 'fixture'}},
                                     active=('near-done-hold', name),
                                     reason='check-build failed: the merged sensor reported a gap')
        update, = fake.updates
        self.assertIn('sofa:retry:' + name + ':1', update['add'])
        self.assertNotIn('sofa:needs-inspection', update['add'])
        note = update['set']['notes']
        self.assertIn('cause: planning', note)
        self.assertIn('last progress: near-done', note)

    def test_a_not_started_planning_failure_reroute_carries_the_policy_delay(self):
        from sofa import failure_policy
        from sofa.controller import recover_planning_attempt

        repo = self.path.parent
        ledger = Ledger.create(repo / 'ledger.db', 1, 1)
        name = 'imported-refactoring.plan-tasks'
        run = ledger.admit([{**pin('plan-tasks', item='not-started-reroute', ceiling=0, routes=[FREE]),
                             'claim_actor': PROJECT_ACTOR,
                             'process': 'imported-refactoring', 'version': 'test'}])
        ledger.begin_request(run, FREE, 4, 4)
        fake = FakeStore({'status': 'in_progress', 'assignee': PROJECT_ACTOR, 'labels': []})
        with (patch('sofa.controller.state_dir', return_value=repo),
              patch('sofa.controller.ledger_path', return_value=repo / 'ledger.db'),
              patch('sofa.controller.activity') as events,
              patch('sofa.controller._store', lambda r: fake),
              patch.object(failure_policy, 'decide',
                           lambda **kwargs: {'action': 'reroute', 'delay': 60})):
            recover_planning_attempt(repo, {}, {name: {'queue': 'fixture'}},
                                     active=('not-started-reroute', name),
                                     reason='NotDispatched: unreconciled provider request')
        update, = fake.updates
        self.assertIn('sofa:retry:' + name + ':1', update['add'])
        note = update['set']['notes']
        self.assertIn('cause: planning reroute', note)
        self.assertIn('last progress: not-started', note)
        # failed_issue carries the pacing delay on the issue.disposition event, not as a note clause.
        event, = [c for c in events.call_args_list if c.args and c.args[0] == 'issue.disposition']
        self.assertEqual(event.kwargs['delay'], '60')

    def test_a_sixth_planning_deferral_parks_at_the_deferral_bound(self):
        from sofa import failure_policy
        from sofa.controller import MAX_DEFERRALS, recover_planning_attempt

        repo = self.path.parent
        ledger = Ledger.create(repo / 'ledger.db', 1, 1)
        name = 'imported-refactoring.plan-tasks'
        run = ledger.admit([{**pin('plan-tasks', item='deferral-bound', ceiling=0, routes=[FREE]),
                             'claim_actor': PROJECT_ACTOR,
                             'process': 'imported-refactoring', 'version': 'test'}])
        ledger.begin_request(run, FREE, 4, 4)
        fake = FakeStore({'status': 'in_progress', 'assignee': PROJECT_ACTOR,
                          'labels': ['sofa:deferred:' + name + ':5']})
        with (patch('sofa.controller.state_dir', return_value=repo),
              patch('sofa.controller.ledger_path', return_value=repo / 'ledger.db'),
              patch('sofa.controller.activity'), patch('sofa.controller._store', lambda r: fake),
              patch.object(failure_policy, 'decide',
                           lambda **kwargs: {'action': 'retry', 'delay': 30})):
            recover_planning_attempt(repo, {}, {name: {'queue': 'fixture'}},
                                     active=('deferral-bound', name),
                                     reason='NotDispatched: unreconciled provider request')
        update, = fake.updates
        self.assertIn('sofa:retry:' + name + ':1', update['add'])
        self.assertFalse(any(label.startswith('sofa:deferred:') for label in update['add']))
        note = update['set']['notes']
        self.assertIn('cause: planning deferred', note)
        self.assertIn(f'limited by: MAX_DEFERRALS={MAX_DEFERRALS}', note)
        self.assertIn('last progress: not-started', note)

    def test_a_near_done_planning_failure_without_a_rerun_keeps_the_policy_delay(self):
        from sofa import failure_policy
        from sofa.controller import recover_planning_attempt

        repo = self.path.parent
        ledger = Ledger.create(repo / 'ledger.db', 1, 1)
        name = 'imported-refactoring.plan-tasks'
        run = ledger.admit([{**pin('plan-tasks', item='near-done-paced', ceiling=0, routes=[FREE]),
                             'claim_actor': PROJECT_ACTOR,
                             'process': 'imported-refactoring', 'version': 'test'}])
        ledger.begin_request(run, FREE, 4, 4)
        fake = FakeStore({'status': 'in_progress', 'assignee': PROJECT_ACTOR, 'labels': []})
        with (patch('sofa.controller.state_dir', return_value=repo),
              patch('sofa.controller.ledger_path', return_value=repo / 'ledger.db'),
              patch('sofa.controller.activity') as events,
              patch('sofa.controller._store', lambda r: fake),
              patch.object(failure_policy, 'decide',
                           lambda **kwargs: {'action': 'retry', 'delay': 45})):
            recover_planning_attempt(repo, {}, {name: {'queue': 'fixture'}},
                                     active=('near-done-paced', name),
                                     reason='check-build failed: the merged sensor reported a gap')
        update, = fake.updates
        self.assertIn('sofa:retry:' + name + ':1', update['add'])
        self.assertFalse(any(label.startswith('sofa:planning-rerun:') for label in update['add']))
        note = update['set']['notes']
        self.assertIn('cause: planning', note)
        self.assertIn('last progress: near-done', note)
        # failed_issue carries the pacing delay on the issue.disposition event, not as a note clause.
        event, = [c for c in events.call_args_list if c.args and c.args[0] == 'issue.disposition']
        self.assertEqual(event.kwargs['delay'], '45')

    def test_every_planning_dispatch_cell_pins_its_failure_facts(self):
        # The four cells around the near-done boost: a hold answer at either progress, the
        # not-started reroute answer, the near-done non-rerun answer, and the deferral bound.
        # Each cell is driven through recover_planning_attempt and asserts the failed_issue
        # note facts and the issue.disposition pacing, so a regression in branch order or in
        # _policy_text token matching reds this case.
        from sofa import failure_policy
        from sofa.controller import MAX_DEFERRALS, recover_planning_attempt

        name = "imported-refactoring.plan-tasks"
        cases = (
            ("near-done-hold", [], "check-build failed: the merged sensor reported a gap",
             {"action": "hold"}, {"cause: planning", "last progress: near-done"}, None, None),
            ("not-started-reroute", [], "NotDispatched: unreconciled provider request",
             {"action": "reroute", "delay": 60},
             {"cause: planning reroute", "last progress: not-started"}, "60", "reroute"),
            ("deferral-bound", ["sofa:deferred:" + name + ":5"],
             "NotDispatched: unreconciled provider request", {"action": "retry", "delay": 30},
             {"cause: planning deferred", f"limited by: MAX_DEFERRALS={MAX_DEFERRALS}",
              "last progress: not-started"}, None, None),
            ("near-done-paced", [], "check-build failed: the merged sensor reported a gap",
             {"action": "retry", "delay": 45},
             {"cause: planning", "last progress: near-done"}, "45", None),
        )
        for item, labels, reason, answer, expected, delay, token in cases:
            with self.subTest(cell=item):
                folder = self.path.parent / item
                folder.mkdir()
                ledger = Ledger.create(folder / "ledger.db", 1, 1)
                try:
                    run = ledger.admit([{**pin("plan-tasks", item=item, ceiling=0, routes=[FREE]),
                                         "claim_actor": PROJECT_ACTOR,
                                         "process": "imported-refactoring", "version": "test"}])
                    ledger.begin_request(run, FREE, 4, 4)
                    fake = FakeStore({"status": "in_progress", "assignee": PROJECT_ACTOR,
                                      "labels": list(labels)})
                    with (patch("sofa.controller.state_dir", return_value=folder),
                          patch("sofa.controller.ledger_path", return_value=folder / "ledger.db"),
                          patch("sofa.controller.activity") as events,
                          patch("sofa.controller._store", lambda r: fake),
                          patch.object(failure_policy, "decide", lambda **kwargs: answer)):
                        recover_planning_attempt(folder, {}, {name: {"queue": "fixture"}},
                                                 active=(item, name), reason=reason)
                finally:
                    ledger.close()
                update, = fake.updates
                self.assertIn("sofa:retry:" + name + ":1", update["add"])
                note = update["set"]["notes"]
                for fact in expected:
                    self.assertIn(fact, note)
                if token:
                    self.assertIn(token, note)
                event, = [c for c in events.call_args_list
                          if c.args and c.args[0] == "issue.disposition"]
                if delay is None:
                    self.assertNotIn("delay", event.kwargs)
                else:
                    self.assertEqual(event.kwargs["delay"], delay)

    def test_a_step_refused_before_it_reserved_defers_on_transient_evidence(self):
        # A delivery step whose `admit` refused a paused pool exits before it reserved, so no run carries the
        # deferral marker and the pause is usually already cleared by recovery time. The controller reads the
        # step transcript instead: a transient pre-inference refusal defers the item without charging a retry.
        # Without the transcript check this charged a retry per failure — one paused pool cascaded into holds.
        from sofa.controller import recover_planning_attempt

        repo = self.path.parent
        Ledger.create(repo/"ledger.db", 1, 1)
        name = "implement.protect-tests"
        log = repo/"step.jsonl"
        log.write_text(json.dumps({"event": "worker.error",
                                   "error": "NotDispatched: unreconciled provider request"}) + "\n",
                       encoding="utf-8")
        fake = FakeStore({"status": "in_progress", "assignee": PROJECT_ACTOR, "labels": []})
        with (patch("sofa.controller.state_dir", return_value=repo),
              patch("sofa.controller.ledger_path", return_value=repo/"ledger.db"),
              patch("sofa.controller.activity"), patch("sofa.controller._store", lambda r: fake)):
            outcome, reason = recover_planning_attempt(repo, {}, {name: {"queue": "fixture"}},
                                                       active=("refused-pre-reserve", name), step_log=str(log))
        self.assertEqual(outcome, "step.deferred")
        self.assertIn("unreconciled provider request", reason)
        update, = fake.updates
        # A provider-side pause is not the item's fault: the item keeps its place (a deferral label records the
        # count, and it is never held) and no retry is charged.
        self.assertEqual(update["add"], ["sofa:deferred:" + name + ":1"])
        self.assertNotIn("sofa:needs-inspection", update["add"])
        self.assertNotIn("attempt 1/", update["set"]["notes"])

    def test_a_step_refused_before_it_reserved_still_fails_on_work_contract_evidence(self):
        # Control: the transcript reader must not turn every pre-reserve failure into a deferral.
        from sofa.controller import recover_planning_attempt

        repo = self.path.parent
        Ledger.create(repo/"ledger.db", 1, 1)
        name = "implement.protect-tests"
        log = repo/"step.jsonl"
        log.write_text(json.dumps({"event": "worker.error",
                                   "error": "check-build failed: lint reported an unused import"}) + "\n",
                       encoding="utf-8")
        fake = FakeStore({"status": "in_progress", "assignee": PROJECT_ACTOR, "labels": []})
        with (patch("sofa.controller.state_dir", return_value=repo),
              patch("sofa.controller.ledger_path", return_value=repo/"ledger.db"),
              patch("sofa.controller.activity"), patch("sofa.controller._store", lambda r: fake)):
            outcome, _reason = recover_planning_attempt(repo, {}, {name: {"queue": "fixture"}},
                                                        active=("refused-pre-reserve", name), step_log=str(log))
        self.assertEqual(outcome, "step.failed")
        update, = fake.updates
        self.assertEqual(update["add"], ["sofa:retry:" + name + ":1"])

    def test_classifier_gateway_checks_deployment_and_distinguishes_rate_limits(self):
        from urllib.error import HTTPError
        from sofa.gateway import NotDispatched
        from sofa.project_planner import StaticModel
        extra = dict(FREE, provider="openrouter", model="fixture:free", options={"deployment": "test"})
        model = StaticModel(dict(base="http://127.0.0.1:4700/v1", model=extra["model"], deployment="test", timeout=5))
        data = {"model": "openrouter/fixture:free", "id": "receipt", "usage": {"prompt_tokens": 4,
                "completion_tokens": 2}, "choices": []}
        with patch("sofa.project_planner.local_json") as upstream:
            for headers in ({}, {"x-litellm-model-id": "substitute"}):
                upstream.return_value = (data, headers)
                with self.assertRaisesRegex(Refused, "deployment ID"):
                    model.infer("request", extra, [], None)
            upstream.return_value = (data, {"x-litellm-model-id": "test"})
            self.assertEqual(model.infer("request", extra, [], None)[:4], ("receipt", extra, 4, 2))
            # A rate limit, an upstream 5xx and a request timeout are all refusals before a completion:
            # defer the model rather than fail the item. A client error still raises.
            for code in (429, 500, 502, 503, 504, 408):
                upstream.side_effect = HTTPError("http://fixture", code, "", {}, None)
                with self.assertRaises(NotDispatched):
                    model.infer("request", extra, [], None)
            upstream.side_effect = HTTPError("http://fixture", 400, "", {}, None)
            with self.assertRaises(HTTPError):
                model.infer("request", extra, [], None)

    def test_delivery_gateway_404_is_a_pre_inference_refusal(self):
        # A gateway 404 (a model LiteLLM cannot route at all, e.g. OpenRouter's "No endpoints found that
        # satisfy the max price for this request") is a refusal before any completion or spend. The delivery
        # gateway must defer the model rather than raise: a fatal exit leaves the request pending, which pauses
        # the whole pool and cascades into holds across every other in-flight step.
        import io
        from urllib.error import HTTPError
        from sofa.gateway import LiteLLM, NotDispatched
        route = dict(FREE, provider="openrouter", model="z-ai/astral-x", options={"deployment": "test"})
        gateway = LiteLLM("http://127.0.0.1:4700", "fixture", None, {"test": ("z-ai/astral-x", route)}, 5)
        body = json.dumps({"error": {"message": "No endpoints found that satisfy the max price for this request",
                                     "type": "invalid_request_error", "code": "404"}}).encode()
        with patch("sofa.gateway.local_json",
                   side_effect=HTTPError("http://fixture", 404, "Not Found", {}, io.BytesIO(body))):
            with self.assertRaises(NotDispatched) as caught:
                gateway.infer("request", route, [], 64)
        self.assertIn("max price", str(caught.exception))

    def test_daily_free_budget_429_is_recognized_and_zeroes_the_model_until_reset(self):
        import io
        from urllib.error import HTTPError
        from sofa.gateway import NotDispatched, daily_budget_reason, daily_budget_reset, reset_in_reason
        from sofa.project_planner import StaticModel

        def refusal(**meta):
            body = {"error": {"code": "429", "provider_specific_fields": {"metadata": meta}}}
            return HTTPError("http://fixture", 429, "", {}, io.BytesIO(json.dumps(body).encode()))
        now = 1796627085  # 2026-12-07 07:04:45 UTC
        daily = dict(limit_source="openrouter_free_tier_daily", headers={"X-RateLimit-Reset": "1796688000000"})
        self.assertEqual(daily_budget_reset(refusal(**daily), now), 1796688000)  # 2026-12-08 00:00:00 UTC
        self.assertEqual(daily_budget_reset(refusal(**{**daily, "headers": {}}), now), 1796688000)
        self.assertEqual(daily_budget_reset(refusal(**{**daily, "headers": {"X-RateLimit-Reset": "5"}}), now), 1796688000)
        for other in ({}, dict(limit_source="openrouter_free_tier_per_minute"), dict(provider_name="upstream")):
            self.assertIsNone(daily_budget_reset(refusal(**other), now))
        self.assertIsNone(daily_budget_reset(HTTPError("http://fixture", 429, "", {}, io.BytesIO(b"not json")), now))
        self.assertEqual(reset_in_reason(daily_budget_reason(1796688000)), 1796688000)
        self.assertIsNone(reset_in_reason("classification gateway refused request: HTTP 429"))
        extra = dict(FREE, provider="openrouter", model="fixture:free", options={"deployment": "test"})
        planner = StaticModel(dict(base="http://127.0.0.1:4700/v1", model=extra["model"], deployment="test", timeout=5))
        with patch("sofa.project_planner.local_json", side_effect=refusal(**daily)), \
                patch("sofa.gateway.time.time", return_value=now):
            with self.assertRaisesRegex(NotDispatched, "free daily budget exhausted; resets 2026-12-08T00:00:00Z"):
                planner.infer("request", extra, [], None)

    def test_ledger_remembers_spent_daily_budget_and_counts_only_sent_requests(self):
        ledger, now = self.ledger, 1796627085
        self.assertIsNone(ledger.exhausted_until("fixture:free", now))
        ledger.exhaust_model("fixture:free", now + 3600, "spent")
        ledger.exhaust_model("other:free", now + 7200, "spent elsewhere")
        self.assertEqual(ledger.exhausted_until("fixture:free", now), (now + 3600, "spent"))
        self.assertIsNone(ledger.exhausted_until("fixture:free", now + 3600))  # reset time reached
        extra = dict(FREE, provider="openrouter", model="fixture:free", options={"deployment": "test"})
        run = ledger.admit([pin("classify", routes=[extra])])
        for state in ("settled", "interrupted", "not-sent"):
            rid = ledger.begin_request(run, extra, 10, 10)
            with ledger.transaction() as db:
                db.execute("UPDATE requests SET state=? WHERE id=?", (state, rid))
        started = time.time()
        self.assertEqual(ledger.requests_since("fixture:free", started - 60), 2)
        self.assertEqual(ledger.requests_since("fixture:free", started + 86400), 0)
        self.assertEqual(ledger.requests_since("other:free", started - 60), 0)

    def test_a_corrective_allowance_permits_reasks_beyond_the_iterations(self):
        # A corrective re-ask is another prompt in the same run, not a new iteration: the pin's allowance caps
        # exactly those extra prompts, so the one-iteration run accepts three requests and refuses the fourth.
        run = self.ledger.admit([{**pin("classify", iterations=1), "allowance": 2}])
        for i in range(3):
            request = self.ledger.begin_request(run, PRIMARY, 12, 8)
            self.ledger.settle(request, f"local-{i}", PRIMARY, 1, 1)
        with self.assertRaisesRegex(Refused, "iteration limit"):
            self.ledger.begin_request(run, PRIMARY, 12, 8)

    def test_dispatch_refuses_a_record_without_metadata_sofa_by_name(self):
        from unittest.mock import Mock

        from sofa.runner import dispatch

        route = {"model": "fixture:free", "provider": "fixture", "input_usd_per_token": 0,
                 "output_usd_per_token": 0, "max_input_tokens": 1000, "max_output_tokens": 1000}
        bundle = {"step": "separate-defects", "process": "internal-intake", "queue": "internal-issues",
                  "next": None, "version": "fixture", "skill": "fixture", "skill_version": "fixture",
                  "tokens": 1000, "iterations": 1, "allowance": 1, "source_path": "internal",
                  "reserve_usd": 0, "routes": [route], "timeout": 60, "policy": {},
                  "host_limits": dict(cpu=0, memory_bytes=0, min_free_memory_bytes=0,
                                      workspace_bytes=0, min_free_disk_bytes=0)}
        row = {"id": "intake-item", "status": "in_progress", "assignee": PROJECT_ACTOR, "priority": 2,
               "title": "Pull intake", "description": "body", "labels": ["sofa:q-internal-issues"],
               "metadata": {}}
        with patch("sofa.runner.subprocess.check_output",
                   return_value=b'{"cpu": 0, "memory": 0, "disk": 0}'):
            with self.assertRaisesRegex(Refused, "invalid trusted intake record: intake-item"):
                dispatch(self.ledger, FakeStore(row), Mock(), Mock(), bundle, routes=[route],
                         output_cap=1000, checkout=Path(self.path.parent), state=self.path.parent,
                         transport=lambda **kwargs: "", owned=("intake-item", PROJECT_ACTOR))

    def test_the_planning_contract_is_surfaced_for_a_reask(self):
        # A reply with the right JSON shape but a nested slip the step contract rejects (an empty design) must
        # come back as a ValueError so the research loop re-asks it, not as a hard failure of the step.
        pin_ = {"step": "design", "policy": {}}
        item = {"metadata": {"sofa": {}}}
        bundle = {"step": "design"}
        with self.assertRaisesRegex(ValueError, "missing text: design"):
            validate_step(pin_, item, bundle, {}, json.dumps({**answer(), "design": "  "}))
        out = validate_step(pin_, item, bundle, {}, json.dumps({**answer(), "design": "Define the trigger graph"}))
        self.assertEqual(out["design"], "Define the trigger graph")

    def test_separate_defects_answers_still_skip_the_planning_contract(self):
        # Task invariant "separate-defects still unchecked": the delegated final block routes
        # every step through validate_step, whose gate keeps category-only answers out of
        # checked_output. Wrong change guarded: dropping or flipping the gate sends a
        # classification answer through the planning contract, which refuses it and would
        # fail every intake classification step.
        pin_ = {"step": "separate-defects", "policy": {}}
        item = {"metadata": {"sofa": {}}}
        bundle = {"step": "separate-defects", "classes": ["enhancement"], "dispositions": ["assessed"]}
        with patch("sofa.planning.checked_output",
                   side_effect=AssertionError("planning contract applied to a separate-defects answer")):
            out = validate_step(pin_, item, bundle, {}, json.dumps(answer()))
        self.assertEqual(out["work_class"], "enhancement")

    def test_dispatch_completes_a_separate_defects_answer_but_still_checks_a_planning_answer(self):
        # protect-tests guard for the collapsed final block (runner.py:376 gate, runner.py:574 final
        # validate_step call inside dispatch). The delegation routes dispatch's final answer through
        # validate_step, whose `bundle["step"] != "separate-defects"` gate must keep category-only
        # answers out of checked_output on this path too. Wrong changes caught: dropping or flipping
        # the gate runs the classification answer through the planning contract, which refuses the
        # blank design with "missing text: design" and fails the intake step instead of completing
        # it; and a final block that stops checking planning answers lets the same reply on step
        # "design" complete instead of raising.
        import hashlib

        from unittest.mock import Mock

        from sofa.gateway import local_json
        from sofa.runner import dispatch

        route = {**FREE, "max_output_tokens": 10000}
        reply = json.dumps({**answer(), "design": ""})

        def infer(request, route_, messages, cap, **kwargs):
            return request, route_, 5, 5, [dict(finish_reason="stop",
                                                message=dict(role="assistant", content=reply))]

        def transport(**kwargs):
            body, _ = local_json(kwargs["base_url"] + "/chat/completions", {},
                                 {"model": kwargs["model"], "max_tokens": 64,
                                  "messages": [{"role": "user", "content": "Go."}]}, 5)
            return body["choices"][0]["message"]["content"]

        gateway = Mock(infer=infer)
        row = {"status": "in_progress", "assignee": PROJECT_ACTOR, "priority": 2,
               "title": "Pin the collapsed final block", "description": "fixture description",
               "labels": ["sofa:q-fixture"],
               "metadata": {"sofa": {"schema_version": 1, "next_step": "separate-defects",
                                     "source": {"path": "fixture", "revision": "0" * 40,
                                                "entry_sha256": hashlib.sha256(
                                                    b"fixture description").hexdigest()}}}}
        bundle = {"step": "separate-defects", "process": "internal-intake", "queue": "fixture",
                  "next": None, "version": "fixture", "skill": "fixture", "skill_version": "fixture",
                  "tokens": 100000, "iterations": 8, "allowance": 2, "source_path": "fixture",
                  "source_file": None, "reserve_usd": 0, "prompt": "Classify the fixture.",
                  "routes": [route], "classes": ["enhancement"], "dispositions": ["assessed"],
                  "host_limits": dict(cpu=0, memory_bytes=0, min_free_memory_bytes=0, workspace_bytes=0,
                                      min_free_disk_bytes=0), "timeout": 60, "policy": {"owner": "owner"}}
        store = FakeStore(row)
        store.project_step = Mock()
        with (patch("sofa.runner.worktree", return_value=Path(self.path.parent) / "tree"),
              patch("sofa.runner.subprocess.check_output", return_value=b'{"cpu": 0, "memory": 0, "disk": 0}')):
            run = dispatch(self.ledger, store, Mock(), gateway, bundle, routes=[route],
                           output_cap=None, checkout=Path(self.path.parent), state=self.path.parent,
                           transport=transport, owned=("task", PROJECT_ACTOR))
        self.assertEqual(self.ledger.get(run)["state"], "done")
        output = json.loads(self.ledger.get(run)["output"])
        self.assertEqual(output["design"], "")   # blank design untouched: checked_output never ran
        self.assertEqual(output["work_class"], "enhancement")

        store = FakeStore({**row, "metadata": {"sofa": {**row["metadata"]["sofa"],
                                                       "next_step": "design"}}})
        store.project_step = Mock()
        with (patch("sofa.runner.worktree", return_value=Path(self.path.parent) / "tree"),
              patch("sofa.runner.subprocess.check_output", return_value=b'{"cpu": 0, "memory": 0, "disk": 0}'),
              patch("sofa.runner.planning_input", return_value=""),
              patch("sofa.planning.step_context", lambda *args, **kwargs: {})):
            with self.assertRaisesRegex(ValueError, "missing text: design"):
                dispatch(self.ledger, store, Mock(), gateway, {**bundle, "step": "design"}, routes=[route],
                         output_cap=None, checkout=Path(self.path.parent), state=self.path.parent,
                         transport=transport, owned=("task", PROJECT_ACTOR))
        with self.ledger.transaction() as db:
            state = db.execute("SELECT state FROM runs ORDER BY rowid DESC LIMIT 1").fetchone()[0]
        self.assertNotEqual(state, "done")

    def test_the_final_block_fails_after_the_corrective_budget_is_spent(self):
        # C1/C4 sensor for the delegated final block. Dispatch's closing planning check must surface the
        # checked_output refusal as ValueError (validate_step's conversion), the corrective loop must
        # re-ask the slip while budget lasts (gateway.py catches ValueError only), and the spent-budget
        # final answer must fail the step without another re-ask. Red at base: the inline final block
        # raises bare diwan.Refused for the same text.
        from unittest.mock import Mock

        import hashlib

        from sofa.gateway import local_json
        from sofa.runner import dispatch

        route = {**FREE, "max_output_tokens": 10000}
        bad = json.dumps({**answer(), "design": "  "})
        rounds, asks = [], []

        def infer(request, route_, messages, cap, **kwargs):
            rounds.append(len(messages))
            asks.append(" ".join(m.get("content") or "" for m in messages if m.get("role") == "user"))
            # A non-research step runs with source=None, so every round must finish "stop": a tool_calls
            # reply raises Refused in _completion before the corrective loop is ever reached.
            return request, route_, 5, 5, [dict(finish_reason="stop",
                                                message=dict(role="assistant", content=bad))]

        def transport(**kwargs):
            body, _ = local_json(kwargs["base_url"] + "/chat/completions", {},
                                 {"model": kwargs["model"], "max_tokens": 64,
                                  "messages": [{"role": "user", "content": "Go."}]}, 5)
            return body["choices"][0]["message"]["content"]

        gateway = Mock(infer=infer)
        bundle = {"step": "design", "process": "internal-intake", "queue": "fixture", "next": None,
                  "version": "fixture", "skill": "fixture", "skill_version": "fixture", "tokens": 100000,
                  "iterations": 8, "allowance": 2, "source_path": "fixture", "source_file": None,
                  "reserve_usd": 0,
                  "prompt": "Define done.", "routes": [route],
                  "host_limits": dict(cpu=0, memory_bytes=0, min_free_memory_bytes=0, workspace_bytes=0,
                                      min_free_disk_bytes=0), "timeout": 60, "policy": {"owner": "owner"}}
        row = {"status": "in_progress", "assignee": PROJECT_ACTOR, "priority": 2,
               "title": "Delegate the final block", "description": "fixture description",
               "labels": ["sofa:q-fixture"],
               "metadata": {"sofa": {"schema_version": 1, "next_step": "design",
                                     "source": {"path": "fixture", "revision": "0" * 40,
                                                "entry_sha256": hashlib.sha256(
                                                    b"fixture description").hexdigest()}}}}
        with (patch("sofa.runner.worktree", return_value=Path(self.path.parent) / "tree"),
              patch("sofa.runner.subprocess.check_output", return_value=b'{"cpu": 0, "memory": 0, "disk": 0}'),
              patch("sofa.runner.planning_input", return_value=""),
              patch("sofa.planning.step_context", lambda *args, **kwargs: {}),
              patch("sofa.research.inspect", return_value=({"exit_code": 0, "output": ""}, True))):
            with self.assertRaisesRegex(ValueError, "missing text: design"):
                dispatch(self.ledger, FakeStore(row), Mock(), gateway, bundle, routes=[route],
                         output_cap=None, checkout=Path(self.path.parent), state=self.path.parent,
                         transport=transport, owned=("task", PROJECT_ACTOR))
        self.assertEqual(len(rounds), 2)   # initial slip + one corrective re-ask; the failure is not re-asked
        self.assertTrue(any("was rejected" in text and "missing text: design" in text for text in asks[1:]))
        with self.ledger.transaction() as db:
            run_id, state = db.execute("SELECT id, state FROM runs").fetchone()
        self.assertNotEqual(state, "done")
        usage = self.ledger.usage(run_id)
        self.assertEqual(len(usage), 2)
        self.assertTrue(all(row["state"] == "settled" for row in usage))

    def test_checked_output_keeps_one_call_site_inside_validate_step(self):
        # C3 sensor: the delegation leaves exactly one checked_output import in runner.py, inside
        # validate_step, so the corrective loop and the final answer share one policy copy; the
        # mount-and-forward helper is the single place that contract is applied. Red at base: dispatch
        # carried its own inline import and call, so the same policy was applied twice.
        text = (Path(__file__).resolve().parents[2] / "src" / "sofa" / "runner.py").read_text(encoding="utf-8")
        self.assertEqual(text.count("from .planning import checked_output"), 1)
        self.assertGreater(text.index("from .planning import checked_output"), text.index("def validate_step"))
        # The helper name itself contains the callee name, so an unanchored count reads it as a second
        # site; pin the one forwarded application and the absence of any direct use in dispatch.
        self.assertEqual(text.count("_tree_checked_output(checked_output"), 1)
        self.assertNotIn("checked_output", text[text.index("def dispatch("):])

    def test_project_models_validates_daily_requests(self):
        from sofa.project_config import project_models
        # Extra classifiers must be a zero-price `:free` OpenRouter route, and daily_requests may only name
        # those. The catalog ships no `:free` route now, so classifiers and daily_requests must be empty here.
        models = dict(planner="local", providers={"openrouter": ["mistralai/mistral-5-flash"]})
        self.assertEqual(project_models(Path("."), models), models)
        for bad in ({"mistralai/mistral-5-flash": 50}, {"other:free": 50}, ["x"]):
            with self.assertRaisesRegex(ValueError, "daily_requests"):
                project_models(Path("."), {**models, "daily_requests": bad})

    def test_controller_keeps_spent_models_out_of_rotation(self):
        from sofa.controller import Controller
        from sofa.gateway import daily_budget_reason, reset_in_reason
        folder = self.path.parent
        ledger = Ledger.create(folder/"ledger.db", .11, .22)
        extra = dict(FREE, provider="openrouter", model="fixture:free", options={"deployment": "test"})
        run = ledger.admit([pin("classify", routes=[extra])])
        for _ in range(2):
            rid = ledger.begin_request(run, extra, 10, 10)
            with ledger.transaction() as db:
                db.execute("UPDATE requests SET state='settled' WHERE id=?", (rid,))
        steps = {"s": dict(slots=["local", "fixture:free"], daily_requests={"fixture:free": 2})}
        with patch("sofa.controller.state_dir", return_value=folder), \
                patch("sofa.controller.ledger_path", return_value=folder/"ledger.db"), \
                patch("sofa.controller.activity") as log:
            controller = Controller(Path("/project"), {}, steps)
            controller.enforce_daily_budgets()
            self.assertEqual(set(controller.unavailable), {"fixture:free"})
            reason = controller.unavailable["fixture:free"][1]
            self.assertIn("2 of 2 requests today", reason)  # C7: substring survives the model prefix
            self.assertTrue(reason.startswith("fixture:free: "))   # C3: labelled once, with this model
            self.assertEqual(reason.count("fixture:free: "), 1)
            self.assertEqual(log.call_args.args[0], "model.budget_exhausted")
            # A provider 429 outranks the local count and survives a controller restart.
            controller = Controller(Path("/project"), {}, {"s": dict(slots=["local", "other:free"])})
            reset = int(time.time()) + 7200
            controller.defer_model("other:free", daily_budget_reason(reset))
            restarted = Controller(Path("/project"), {}, {"s": dict(slots=["local", "other:free"])})
            restarted.enforce_daily_budgets()
            self.assertEqual(set(restarted.unavailable), {"other:free"})
            stored = restarted.unavailable["other:free"][1]
            self.assertTrue(stored.startswith("other:free: "))    # C3: ledger record is labelled
            self.assertEqual(stored.count("other:free: "), 1)     # C3: restart re-read not double-prefixed
            self.assertEqual(reset_in_reason(stored), reset)      # C4: prefixed text still parses
            self.assertGreater(restarted.unavailable["other:free"][0] - time.monotonic(), 7000)

    def test_planning_steps_that_write_code_facing_output_can_read_the_source(self):
        from sofa.research import RESEARCH_STEPS
        self.assertGreaterEqual(RESEARCH_STEPS, {"separate-defects", "classify", "classify-indirect", "dedupe",
                                                 "define-done", "plan-tasks", "understand-problem", "scope-check",
                                                 "design", "bisect-blame", "diagnostic-coverage", "assess-finding"})
        self.assertNotIn("reproduce", RESEARCH_STEPS)

    def test_dedupe_shows_the_model_only_the_closest_candidates(self):
        from sofa.planning import shortlist
        item = dict(id="new", title="Flush() should block until durable",
                    description="LogManager::Flush returns before the WAL is fsynced; callers assume durability.")
        pool = [dict(id=f"other-{i}", title=f"Tidy includes in file {i}", description=f"Remove <ranges> from tu{i}.cpp")
                for i in range(40)]
        pool += [dict(id="twin", title="Implement real Flush() semantics",
                      description="LogManager::Flush must wait until the WAL is durable (fsync) before returning " * 40),
                 dict(id="related", title="Persist LSN across restarts", description="WAL header must keep the LSN.")]
        short = shortlist(item, pool, limit=5, cap=200)
        self.assertEqual([r["id"] for r in short], ["twin", "related"])  # Unrelated issues are not padded in
        self.assertEqual(len(shortlist(item, pool, limit=1, cap=200)), 1)
        self.assertLessEqual(len(short[0]["description"]), 200)  # Long descriptions are cut
        self.assertEqual(short, shortlist(item, pool, limit=5, cap=200))  # Deterministic
        self.assertEqual(set(short[0]), {"id", "title", "description"})

    def test_two_items_plan_at_once_up_to_the_worker_count(self):
        # C4: one advance fills every free worker slot, and never more than the limit allows. The total cap is
        # the delivery workers plus the dedicated classifier worker(s).
        from sofa.controller import Controller
        from sofa.storage import Store
        folder = self.path.parent
        store = Store(folder)
        labels = ["sofa:q-intake", "sofa:next-intake", "sofa:q-dedupe", "sofa:next-dedupe"]
        for iid, title in (("item-1", "first"), ("item-2", "second"), ("item-3", "third")):
            store.create(id=iid, title=title, issue_type="task", labels=list(labels))
        steps = {"p.intake": dict(type="task", queue="intake", cursor="intake", timeout_seconds=60),
                 "p.dedupe": dict(type="task", queue="dedupe", cursor="dedupe", timeout_seconds=60)}
        with (patch("sofa.controller.new_step_log", return_value=folder/"planner.jsonl"),
              patch("sofa.controller.activity"),
              patch("sofa.project_planner.health", return_value=("local", None, [], None)),
              patch("sofa.controller.subprocess.Popen")):
            # 2 delivery slots + 1 classifier slot
            controller = Controller(folder, {"SOFA_MAX_WORKERS": "3", "SOFA_STEP_LOG_DIR": str(folder)}, steps)
            controller.decisions_at = controller.cursor_at = float("inf")
            controller.advance()
            self.assertIn("item-1", controller.workers)
            self.assertIn("item-2", controller.workers)
            controller = Controller(folder, {"SOFA_MAX_WORKERS": "1", "SOFA_STEP_LOG_DIR": str(folder)}, steps)
            controller.decisions_at = controller.cursor_at = float("inf")
            controller.advance()
            self.assertEqual(set(controller.workers), {"item-3"})

    def test_planning_selector_accepts_any_issue_type_while_delivery_keeps_its_filter(self):
        from sofa.controller import step_selector

        planning = {"internal-intake.separate-defects": dict(
            type="chore", queue="internal-issues", cursor="separate-defects", first=True,
            process="internal-intake", timeout_seconds=60)}
        labels, excluded, type_ = step_selector(planning, "internal-intake.separate-defects")
        self.assertEqual(labels, ["sofa:q-internal-issues"])
        self.assertIsNone(type_)
        delivery = {"implement.implement": dict(
            type="task", queue="ready-for-implementation", cursor="implement", delivery=True,
            process="implement", timeout_seconds=60)}
        self.assertEqual(step_selector(delivery, "implement.implement")[2], "task")

    def test_a_busy_delivery_model_does_not_starve_the_classifier_slot(self):
        from sofa.controller import Controller
        from sofa.controller import Worker
        from sofa.storage import Store

        folder = self.path.parent
        store = Store(folder)
        store.create(id="intake-1", title="unclassified", issue_type="task",
                     labels=["sofa:q-intake"])
        steps = {"internal-intake.separate-defects": dict(
            type="task", queue="intake", cursor="separate-defects", first=True,
            timeout_seconds=60, model="pool-model", slots=["pool-model"])}
        with (patch("sofa.controller.new_step_log", return_value=folder/"classifier.jsonl"),
              patch("sofa.controller.activity"),
              patch("sofa.controller.concurrency_limits", return_value=(12, 4)),
              patch("sofa.project_planner.health", return_value=("pool-model", None, [], None)),
              patch("sofa.controller.subprocess.Popen")):
            controller = Controller(folder, {"SOFA_MAX_WORKERS": "3",
                                             "SOFA_STEP_LOG_DIR": str(folder)}, steps)
            controller.workers["busy"] = Worker(
                dict(step="implement.implement", issue="busy", started_at=time.time(),
                     step_log=str(folder/"busy.jsonl"), model="pool-model"),
                time.monotonic() + 60, [])
            controller.decisions_at = controller.cursor_at = float("inf")
            controller.advance()
            self.assertIn("intake-1", controller.workers)

    def test_worker_count_comes_from_the_profile_per_project_limit(self):
        from sofa.controller import Controller, concurrency
        profile = {"scheduling": {"concurrency": {"per_project": 4}}}
        with (patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})),
              patch("sofa.profile.load_profile", return_value=(profile, {}))):
            # delivery workers plus the dedicated classifier worker (default 1)
            self.assertEqual(concurrency(Path("/project")), 5)
        with (patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})),
              patch("sofa.profile.load_profile",
                    return_value=({"scheduling": {"concurrency": {"per_project": 4, "classifier": 1}}}, {}))):
            self.assertEqual(concurrency(Path("/project")), 5)
        with (patch("sofa.project_config.load_workflow", return_value=({}, {"profile": "mvp"}, {})),
              patch("sofa.profile.load_profile", side_effect=ValueError("profile unavailable"))):
            self.assertEqual(concurrency(Path("/project")), 2)
        with patch("sofa.project_config.load_workflow", side_effect=ValueError("workflow unavailable")):
            self.assertEqual(concurrency(Path("/project")), 2)
        self.assertEqual(Controller(Path("/project"), {}, {}).max_workers, 1)
        self.assertEqual(Controller(Path("/project"), {"SOFA_MAX_WORKERS": "0"}, {}).max_workers, 1)

    def test_invalid_classification_is_metered_even_if_schema_ignored(self):
        from sofa.gateway import bridge, local_json
        from sofa.project_planner import StaticModel
        from sofa.runner import classification_schema

        bundle = {"classes": ["enhancement"], "dispositions": ["assessed"]}
        model = StaticModel(dict(base="http://127.0.0.1:8000/v1", model=FREE["model"], timeout=5),
                            schema=classification_schema(bundle))
        # The schema is sent when the catalog marks the model as the local Strata route, not when the gateway's
        # owned_by says so: LiteLLM hardcodes owned_by to openai for every deployment (BerriAI/litellm#5275).
        for local in (True, False):
            run = self.ledger.admit([pin("separate-defects", routes=[FREE], ceiling=0)])
            reply = dict(id="receipt-"+run, model=FREE["model"], usage=dict(prompt_tokens=5, completion_tokens=3),
                         choices=[dict(finish_reason="stop", message=dict(role="assistant", content="Some prose."))])
            served = {FREE["model"]} if local else set()
            with patch("sofa.project_planner.check_model", return_value={"owned_by": "openai"}), \
                    patch("sofa.project_planner.local_models", return_value=served):
                model.health(FREE)
            with patch("sofa.project_planner.local_json", return_value=(reply, {})) as provider:
                with bridge(self.ledger, run, FREE, "alias", model, None) as (url, turn):
                    body, _ = local_json(url+"/chat/completions", {}, dict(model="alias",
                                         messages=[dict(role="user", content="Classify the fixture.")]), 5)
            self.assertEqual("response_format" in provider.call_args.args[2], local)
            provider.assert_called_once()
            self.assertTrue(turn["charged"])
            with self.assertRaisesRegex(ValueError, "assistant reply is not a single JSON object"):
                result(body["choices"][0]["message"]["content"], bundle)
            self.ledger.cancel(run, "invalid result")
            usage, = self.ledger.usage(run)
            self.assertEqual((usage["state"], usage["receipt"], usage["output"]), ("settled", reply["id"], 3))

    def test_only_project_local_attempts_can_retire_without_a_receipt(self):
        for actor, route in ((None, FREE), ("different-controller", FREE), (PROJECT_ACTOR, PRIMARY)):
            run = self.ledger.admit([{**pin(routes=[route]), "claim_actor": actor}])
            req = self.ledger.begin_request(run, route, 4, 4)
            with self.assertRaises(Refused):
                self.ledger.retire_local_attempt(run, "interrupted")
            self.assertEqual(self.ledger.usage(run)[0]["state"], "pending")
            self.ledger.not_sent(req)
            self.ledger.cancel(run, "fixture completed")

    def test_retire_and_cancel_store_optional_error_fields(self):
        # Guard: retire_local_attempt/cancel accept keyword-only error/error_class and store them durably, and an
        # omitted keyword preserves the previously stored value (COALESCE) instead of clearing it.
        retired = self.ledger.admit([{**pin(routes=[FREE], ceiling=0), "claim_actor": PROJECT_ACTOR}])
        self.ledger.retire_local_attempt(retired, "worker exited", error="timeout", error_class="provider")
        row = self.ledger.get(retired)
        self.assertEqual((row["state"], row["report"]), ("failed", "worker exited"))
        self.assertEqual((row["error"], row["error_class"]), ("timeout", "provider"))

        failed = self.ledger.admit([pin("implement", ceiling=.1)])
        self.ledger.cancel(failed, "refused before inference", error="refused", error_class="gateway")
        row = self.ledger.get(failed)
        self.assertEqual((row["state"], row["report"]), ("failed", "refused before inference"))
        self.assertEqual((row["error"], row["error_class"]), ("refused", "gateway"))

        uncertain = self.ledger.admit([pin("implement", ceiling=.1)])
        self.ledger.begin_request(uncertain, PRIMARY, 4, 4)
        with self.assertRaisesRegex(Refused, "unreconciled"):
            self.ledger.cancel(uncertain, "first report", error="unreconciled", error_class="provider")
        with self.assertRaisesRegex(Refused, "unreconciled"):
            self.ledger.cancel(uncertain, "second report")
        row = self.ledger.get(uncertain)
        self.assertEqual(row["report"], "second report")
        self.assertEqual((row["error"], row["error_class"]), ("unreconciled", "provider"))

    def test_local_retirement_preserves_settled_usage_and_unrelated_blocks(self):
        run = self.ledger.admit([{**pin(routes=[FREE], ceiling=0), "claim_actor": PROJECT_ACTOR}])
        known = self.ledger.begin_request(run, FREE, 4, 4)
        self.ledger.settle(known, "measured", FREE, 3, 2)
        self.ledger.begin_request(run, FREE, 5, 5)
        self.ledger.pause("insufficient host capacity")
        self.ledger.hold("operator", "do not dispatch")
        self.ledger.retire_local_attempt(run, "interrupted")
        measured, unknown = self.ledger.usage(run)
        self.assertEqual((measured["receipt"], measured["input"], measured["output"]), ("measured", 3, 2))
        self.assertEqual((unknown["state"], unknown["receipt"], unknown["input"], unknown["output"]),
                         ("interrupted", None, None, None))
        self.assertEqual(self.ledger.holds(), {"operator": "do not dispatch"})
        with self.ledger.transaction() as db:
            self.assertEqual(tuple(db.execute("SELECT paused,period FROM pool").fetchone()), ("insufficient host capacity", 1))

    def test_local_bridge_preserves_harness_length_and_meters_actual_reply(self):
        from sofa.gateway import bridge, local_json
        from sofa.project_planner import StaticModel

        route = {**FREE, "max_output_tokens": 12000}
        model = StaticModel(dict(base="http://127.0.0.1:8000/v1", model=route["model"], timeout=10))
        for limit, usage in ((None, 5000), (6000, 5000)):
            with self.subTest(limit=limit):
                run = self.ledger.admit([{**pin(ceiling=0, routes=[route]), "tokens": 12000}])
                reply = dict(model=route["model"], id="receipt-"+run,
                             usage=dict(prompt_tokens=3, completion_tokens=usage),
                             choices=[dict(finish_reason="stop", message=dict(role="assistant", content="done"))])
                body = dict(model="local", messages=[dict(role="user", content="test")])
                if limit is not None:
                    body["max_tokens"] = limit
                with patch("sofa.project_planner.local_json", return_value=(reply, {})) as provider:
                    with bridge(self.ledger, run, route, "local", model, None) as (url, _):
                        local_json(url+"/chat/completions", {}, body, 5)
                upstream = provider.call_args.args[2]
                if limit is None:
                    self.assertNotIn("max_tokens", upstream)
                else:
                    self.assertEqual(upstream["max_tokens"], limit)
                self.assertEqual(self.ledger.usage(run)[0]["output"], usage)
                self.ledger.complete(run, answer())
                self.ledger.published(run)

        run = self.ledger.admit([pin(routes=[PRIMARY])])
        with self.assertRaisesRegex(Refused, "explicit output reservation"):
            self.ledger.begin_request(run, PRIMARY, 3, None)

    def test_transcript_keeps_tool_call_even_when_bridge_refuses_it(self):
        from functools import partial
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from threading import Thread
        from urllib.error import HTTPError
        from sofa.activity import new_step_log, record
        from sofa.gateway import bridge, local_json
        from sofa.project_planner import StaticModel

        tool = {"id": "call-test", "type": "function", "function": {"name": "fixture", "arguments": '{"n":42}'}}
        class Provider(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                self.send_response(200)
                self.send_header("Set-Cookie", "fixture-transport-secret")
                self.end_headers()
                self.wfile.write(json.dumps(dict(id="fixture", model=FREE["model"],
                    usage=dict(prompt_tokens=1, completion_tokens=1), choices=[dict(finish_reason="tool_calls",
                    message=dict(role="assistant", tool_calls=[tool]))])).encode())

        path = new_step_log(self.path.parent, True)
        log = partial(record, path)
        run = self.ledger.admit([pin(routes=[FREE], ceiling=0)])
        with HTTPServer(("127.0.0.1", 0), Provider) as server:
            thread = Thread(target=server.handle_request)
            server.timeout = 5
            thread.start()
            try:
                op = dict(base=f"http://127.0.0.1:{server.server_port}/v1", model=FREE["model"], timeout=5)
                with self.assertRaisesRegex(Refused, "complete response"):
                    with bridge(self.ledger, run, FREE, "local", StaticModel(op, log), 3, record=log) as (url, _):
                        with self.assertRaises(HTTPError) as refusal:
                            local_json(url+"/chat/completions", {"Authorization": "fixture-client-secret"},
                                       dict(model="local", messages=[dict(role="user", content="test")]), 5)
                        refusal.exception.close()
            finally:
                thread.join()
        log("opencode.event", body={"error": {"url": url, "requestHeaders": {"secret": "fixture-event-secret"}}})
        text = path.read_text()
        for secret in (url, "fixture-client-secret", "fixture-event-secret", "fixture-transport-secret"):
            self.assertNotIn(secret, text)
        rows = [json.loads(line) for line in text.splitlines()]
        reply, = [e for e in rows if e["event"] == "provider.response"]
        self.assertEqual(reply["body"]["choices"][0]["message"]["tool_calls"], [tool])
        self.assertIn("bridge.error", [r["event"] for r in rows])

    def test_stream_headers_do_not_wait_for_the_provider(self):
        from threading import Event
        from urllib.request import Request, urlopen
        from unittest.mock import Mock
        from sofa.gateway import bridge

        headers_received = Event()
        def infer(request, route, *args):
            if not headers_received.wait(5):
                raise AssertionError("client did not receive headers before completion")
            return request, route, 4, 2, [dict(finish_reason="stop", message=dict(role="assistant", content="ok"))]

        run = self.ledger.admit([pin(routes=[FREE], ceiling=0)])
        body = json.dumps(dict(model="local", messages=[], stream=True)).encode()
        with bridge(self.ledger, run, FREE, "local", Mock(infer=infer), 3) as (url, _):
            with urlopen(Request(url+"/chat/completions", data=body), timeout=5) as response:
                self.assertEqual((response.status, response.headers["Content-Type"]), (200, "text/event-stream"))
                headers_received.set()
                self.assertTrue(response.read().endswith(b"data: [DONE]\n\n"))

    def test_final_planning_answers_are_constrained_to_a_json_object(self):
        from sofa.project_planner import StaticModel
        data = {"model": "local", "id": "receipt", "usage": {"prompt_tokens": 4, "completion_tokens": 2}, "choices": []}
        for schema, expected in ((None, {"type": "json_object"}), ({"type": "object"}, "json_schema")):
            model = StaticModel(dict(base="http://127.0.0.1:4700/v1", model="local", timeout=5), schema=schema)
            model.json_mode = True
            with patch("sofa.project_planner.local_json", return_value=(data, {})) as upstream:
                model.infer("r1", FREE, [], None)
                model.infer("r2", FREE, [], None, tools=[{"type": "function"}])
            final, research = (c.args[2] for c in upstream.call_args_list)
            self.assertEqual(final["response_format"]["type"], expected if isinstance(expected, str) else "json_object")
            self.assertNotIn("response_format", research)  # Tool rounds stay free-form
        plain = StaticModel(dict(base="http://127.0.0.1:4700/v1", model="local", timeout=5))
        with patch("sofa.project_planner.local_json", return_value=(data, {})) as upstream:
            plain.infer("r3", FREE, [], None)
        self.assertNotIn("response_format", upstream.call_args.args[2])  # Only servers known to support it

    def test_dedupe_can_search_the_tracker_but_only_name_issues_it_was_shown(self):
        from unittest.mock import Mock
        from sofa.gateway import _completion
        from sofa.planning import checked_output
        from sofa.research import search
        from sofa.runner import tracker_for

        pool = [dict(id="twin", title="Flush() must be durable", description="LogManager::Flush fsync WAL"),
                dict(id="far", title="Tidy includes", description="remove ranges header")]
        context = {"candidates": [], "_pool": pool, "_shown": set()}
        tracker = tracker_for(context)
        self.assertIsNone(tracker_for({"candidates": []}))
        self.assertEqual([m["id"] for m in tracker("Flush WAL durable")], ["twin"])  # No match for 'far'
        self.assertEqual(context["_shown"], {"twin"})
        for bad in ('{"query": " ", "then_answer": true}', '{"query": "x"}', '{"query": 1, "then_answer": true}'):
            with self.assertRaises(Refused):
                search(tracker, {"name": "search_issues", "arguments": bad})
        route = {**FREE, "max_output_tokens": 10000}
        run = self.ledger.admit([{**pin("dedupe", routes=[route], iterations=3), "tokens": 100000}])
        call = {"id": "call-1", "type": "function", "function": {"name": "search_issues",
                "arguments": json.dumps(dict(query="Flush WAL", then_answer=True))}}
        replies = [("tool_calls", {"tool_calls": [call]}), ("stop", {"content": "{}"})]
        def infer(request, route, messages, cap, **kwargs):
            reason, msg = replies.pop(0)
            if reason == "tool_calls":
                self.assertEqual([t["function"]["name"] for t in kwargs["tools"]], ["inspect_source", "search_issues"])
            return request, route, 5, 5, [dict(finish_reason=reason, message={"role": "assistant", **msg})]
        context["_shown"] = set()
        seen = []
        _completion(self.ledger, run, route, Mock(infer=infer), [{"role": "user", "content": "Dedupe."}], None,
                    Path("fixture"), lambda event, **kw: seen.append(kw["body"]), {}, time.monotonic()+30, 0, tracker)
        self.assertEqual(seen[0]["matches"][0]["id"], "twin")
        self.assertEqual(context["_shown"], {"twin"})
        out = dict(decision="duplicate", original="twin", evidence="same")
        self.assertEqual(checked_output({"step": "dedupe", "policy": {}}, {"metadata": {"sofa": {}}}, out, context)
                         ["compared"], ["twin"])
        context["_shown"] = set()
        with self.assertRaisesRegex(Refused, "compared original"):
            checked_output({"step": "dedupe", "policy": {}}, {"metadata": {"sofa": {}}}, dict(out), context)
        self.ledger.cancel(run, "end fixture")

    def test_a_named_search_refusal_reaches_the_model_and_the_step_continues(self):
        # C4: a bad search_issues argument must reach the model as the appended tool message
        # body {"error": "invalid search_issues arguments: <field> <rule>"}, and the step must
        # continue to the next round instead of failing. The refused call must never reach the
        # tracker, and the named field and rule must survive into the tool message it reads.
        # Mutation that must fail this case: src/sofa/gateway.py
        # {"error": str(exc)} -> {"error": "tool call refused"}.
        from unittest.mock import Mock

        from sofa.gateway import _completion

        served = []

        def tracker(query, **kwargs):
            served.append(query)
            return ["m1"]

        bad = {"id": "call-1", "type": "function", "function": {"name": "search_issues",
               "arguments": json.dumps({"path": "  ", "then_answer": True})}}
        good = {"id": "call-2", "type": "function", "function": {"name": "search_issues",
                "arguments": json.dumps({"query": "durable", "then_answer": True})}}
        replies = [("tool_calls", {"tool_calls": [bad]}), ("tool_calls", {"tool_calls": [good]}),
                   ("stop", {"content": "{}"})]
        rounds = []
        route = {**FREE, "max_output_tokens": 10000}

        def infer(request, route, messages, cap, **kwargs):
            rounds.append([m for m in messages if m.get("role") == "tool"])
            reason, msg = replies.pop(0)
            return request, route, 5, 5, [dict(finish_reason=reason, message={"role": "assistant", **msg})]

        run = self.ledger.admit([{**pin("dedupe", routes=[route], iterations=4), "tokens": 100000}])
        bodies = []
        _, _, _, reply = _completion(self.ledger, run, route, Mock(infer=infer),
                                     [{"role": "user", "content": "Dedupe."}], None, Path("fixture"),
                                     lambda event, **kw: bodies.append(kw["body"]), {},
                                     time.monotonic() + 30, 0, tracker)
        self.assertEqual(bodies[0],
                         {"error": "invalid search_issues arguments: path empty after stripping"})
        self.assertEqual(bodies[1], {"matches": ["m1"], "total": 1,
                                     "truncated": False, "window_seconds": 0})
        self.assertEqual(len(rounds[1]), 1)   # the refusal was handed back as the tool message
        self.assertEqual(rounds[1][0]["tool_call_id"], "call-1")  # its own call
        self.assertIn("invalid search_issues arguments: path empty after stripping",
                      rounds[1][0]["content"])
        self.assertEqual(served, ["durable"])  # the refused call never reached the tracker
        self.assertEqual(reply["content"], "{}")   # the step continued to the final round, not failed
        self.ledger.cancel(run, "end fixture")

    def test_stream_sends_keepalive_comments_while_the_provider_works(self):
        from urllib.request import Request, urlopen
        from unittest.mock import Mock
        from sofa.gateway import bridge

        def infer(request, route, *args):
            time.sleep(0.4)
            return request, route, 4, 2, [dict(finish_reason="stop", message=dict(role="assistant", content="ok"))]

        run = self.ledger.admit([pin(routes=[FREE], ceiling=0)])
        body = json.dumps(dict(model="local", messages=[], stream=True)).encode()
        with patch("sofa.gateway.HEARTBEAT_SECONDS", 0.05), \
                bridge(self.ledger, run, FREE, "local", Mock(infer=infer), 3) as (url, _):
            with urlopen(Request(url+"/chat/completions", data=body), timeout=5) as response:
                data = response.read()
        self.assertGreaterEqual(data.count(b": keep-alive\n\n"), 2)
        self.assertTrue(data.index(b": keep-alive") < data.index(b"data: ") and data.endswith(b"data: [DONE]\n\n"))

    def test_disconnect_does_not_retry_writes_or_mask_provider_reset(self):
        from contextlib import nullcontext
        from http.client import RemoteDisconnected
        from http.server import BaseHTTPRequestHandler, HTTPServer
        from unittest.mock import Mock
        from sofa.gateway import bridge, local_json

        for failure in (None, ConnectionResetError("upstream reset")):
            with self.subTest(failure=failure):
                run = self.ledger.admit([pin(routes=[FREE], ceiling=0)])
                gateway, log = Mock(), Mock()
                gateway.infer.return_value = ("receipt", FREE, 4, 2, [
                    dict(finish_reason="stop", message=dict(role="assistant", content="ok"))])
                gateway.infer.side_effect = failure
                with (patch.object(BaseHTTPRequestHandler, "end_headers", side_effect=BrokenPipeError) as write,
                      patch.object(HTTPServer, "handle_error") as traceback):
                    with self.assertRaises(ConnectionResetError) if failure else nullcontext() as error:
                        with bridge(self.ledger, run, FREE, "local", gateway, 3, record=log) as (url, _):
                            with self.assertRaises(RemoteDisconnected):
                                local_json(url+"/chat/completions", {}, dict(model="local", messages=[]), 5)
                write.assert_called_once()
                traceback.assert_not_called()
                self.assertEqual([c.args[0] for c in log.call_args_list],
                                 (["bridge.error"] if failure else []) + ["bridge.disconnected"])
                usage, = self.ledger.usage(run)
                if failure:
                    self.assertIs(error.exception, failure)
                    self.assertEqual(usage["state"], "pending")
                else:
                    self.assertEqual((usage["state"], usage["receipt"], usage["output"]), ("settled", "receipt", 2))
                    self.ledger.cancel(run, "client disconnected")

    def test_failed_stream_closes_without_a_second_status_or_inference(self):
        from urllib.error import HTTPError
        from urllib.request import Request, urlopen
        from unittest.mock import Mock
        from sofa.gateway import bridge

        gateway = Mock()
        gateway.infer.side_effect = ConnectionResetError("provider reset")
        run = self.ledger.admit([pin(routes=[FREE], ceiling=0)])
        body = json.dumps(dict(model="local", messages=[], stream=True)).encode()
        with self.assertRaisesRegex(ConnectionResetError, "provider reset"):
            with bridge(self.ledger, run, FREE, "local", gateway, 3) as (url, _):
                request = Request(url+"/chat/completions", data=body)
                with urlopen(request, timeout=5) as response:
                    self.assertEqual((response.status, response.read()), (200, b""))
                with self.assertRaises(HTTPError) as duplicate:
                    urlopen(request, timeout=5)
                self.assertEqual(duplicate.exception.code, 403)
                duplicate.exception.close()
        gateway.infer.assert_called_once()

    def test_research_reserves_final_request_and_never_executes_text(self):
        from unittest.mock import Mock
        from sofa.gateway import _completion
        route = {**FREE, "max_output_tokens": 10000}
        calls = [{"id": "call-1", "type": "function", "function": {"name": "inspect_source",
                  "arguments": json.dumps(dict(command="ls", then_answer=False))}}]
        replies = [("tool_calls", {"tool_calls": calls}), ("stop", {"content": json.dumps(answer())}),
                   ("stop", {"content": "<tool_call>not a protocol call</tool_call>"})]
        def infer(request, route, messages, cap, **kwargs):
            reason, msg = replies.pop(0)
            return request, route, 50, 40, [dict(finish_reason=reason, message={"role": "assistant", **msg})]
        gateway = Mock()
        gateway.infer.side_effect = infer
        for valid in (True, False):
            run = self.ledger.admit([{**pin("separate-defects", routes=[route], iterations=2), "tokens": 16000}])
            with patch("sofa.research.inspect", return_value=({"exit_code": 0, "output": "evidence"}, False)) as shell:
                args = (self.ledger, run, route, gateway, [{"role": "user", "content": "Classify."}], None,
                        Path("fixture"), None, {}, time.monotonic()+10)
                if valid:
                    _, _, _, reply = _completion(*args)
                    self.assertEqual(json.loads(reply["content"]), answer())
                    self.assertNotIn("tools", gateway.infer.call_args.kwargs)
                    shell.assert_called_once()
                    self.assertEqual([r["state"] for r in self.ledger.usage(run)], ["settled", "settled"])
                else:
                    with self.assertRaisesRegex(Refused, "requires structured inspect_source tool_calls"):
                        _completion(*args)
                    shell.assert_not_called()
                    self.assertEqual([r["state"] for r in self.ledger.usage(run)], ["settled"])
            self.ledger.cancel(run, "end fixture")

    def test_research_accepts_a_valid_final_answer_while_tools_are_still_offered(self):
        from unittest.mock import Mock
        from sofa.gateway import _completion
        route = {**FREE, "max_output_tokens": 10000}
        calls = [{"id": "call-1", "type": "function", "function": {"name": "inspect_source",
                  "arguments": json.dumps(dict(command="ls", then_answer=False))}}]
        replies = [("tool_calls", {"tool_calls": calls}), ("stop", {"content": json.dumps(answer())})]
        sent = []
        def infer(request, route, messages, cap, **kwargs):
            sent.append(kwargs)
            reason, msg = replies.pop(0)
            return request, route, 50, 40, [dict(finish_reason=reason, message={"role": "assistant", **msg})]
        gateway = Mock()
        gateway.infer.side_effect = infer
        run = self.ledger.admit([{**pin("separate-defects", routes=[route], iterations=4), "tokens": 24000}])
        with patch("sofa.research.inspect", return_value=({"exit_code": 0, "output": "evidence"}, False)) as shell:
            _, _, _, reply = _completion(self.ledger, run, route, gateway,
                                         [{"role": "user", "content": "Classify."}], None, Path("fixture"),
                                         None, {}, time.monotonic() + 30)
            self.assertEqual(json.loads(reply["content"]), answer())
            self.assertIn("tools", sent[0])
            self.assertIn("tools", sent[1])
            shell.assert_called_once()
            self.assertEqual([r["state"] for r in self.ledger.usage(run)], ["settled", "settled"])
        self.ledger.cancel(run, "end fixture")

    def test_a_refused_tool_call_is_handed_back_instead_of_failing_the_step(self):
        # A malformed read_memory call (here: neither key nor link) is a correctable turn, not a reason to abort
        # the classification: the refusal becomes the tool result and the model gets its next round.
        from unittest.mock import Mock
        from sofa.gateway import _completion
        route = {**FREE, "max_output_tokens": 10000}
        bad = {"id": "call-1", "type": "function",
               "function": {"name": "read_memory", "arguments": json.dumps({"then_answer": False})}}
        good = {"id": "call-2", "type": "function",
                "function": {"name": "read_memory", "arguments": json.dumps({"key": "architecture", "then_answer": True})}}
        replies = [("tool_calls", {"tool_calls": [bad]}), ("tool_calls", {"tool_calls": [good]}),
                   ("stop", {"content": json.dumps(answer())})]
        sent = []
        def infer(request, route, messages, cap, **kwargs):
            sent.append(messages)
            reason, msg = replies.pop(0)
            return request, route, 5, 5, [dict(finish_reason=reason, message={"role": "assistant", **msg})]
        run = self.ledger.admit([{**pin("separate-defects", routes=[route], iterations=4), "tokens": 20000}])
        reader = Mock(return_value={"note": {"key": "architecture"}})
        _, _, _, reply = _completion(self.ledger, run, route, Mock(infer=infer),
                                     [{"role": "user", "content": "Classify."}], None, Path("fixture"), None, {},
                                     time.monotonic()+30, 0, None, reader)
        self.assertEqual(json.loads(reply["content"]), answer())
        tool_results = [m for m in sent[1] if m.get("role") == "tool"]
        self.assertEqual(len(tool_results), 1)
        self.assertIn("invalid read_memory arguments", tool_results[0]["content"])
        reader.assert_called_once()
        self.ledger.cancel(run, "end fixture")

    def test_truncated_output_ends_on_a_line_and_says_where_to_resume(self):
        from unittest.mock import Mock
        from sofa.research import CAP, inspect
        text = b"".join(b"line %d\n" % i for i in range(1, 5000))
        def run(argv, stdout, **kwargs):
            stdout.write(text[:CAP+1])
            return Mock(returncode=0)
        function = {"name": "inspect_source", "arguments": json.dumps(dict(command="cat big", then_answer=False))}
        with patch("sofa.research.sandbox_command", return_value=[]), patch("sofa.research.subprocess.run", run):
            value, _ = inspect(Path("fixture"), function, time.monotonic()+10)
        self.assertTrue(value["truncated"])
        self.assertTrue(value["output"].endswith("\n"))
        self.assertEqual(value["output"].count("\n"), value["lines"])
        self.assertIn(f"sed -n '{value['lines']+1},<end>p'", value["note"])
        with patch("sofa.research.sandbox_command", return_value=[]), \
                patch("sofa.research.subprocess.run", lambda argv, stdout, **kw: Mock(returncode=0)):
            value, _ = inspect(Path("fixture"), function, time.monotonic()+10)
        self.assertEqual((value["output"], value["lines"], value["truncated"]), ("", 0, False))
        self.assertNotIn("note", value)

    def test_wall_clock_budget_controls_each_request_and_tool(self):
        from unittest.mock import Mock
        from sofa.gateway import _completion
        from sofa.research import inspect

        route = {**FREE, "max_output_tokens": 16000}
        for durations in ([90, 150], [360]):
            # A research round must not eat the final-answer reserve: after the first 90 s round only 270 s of
            # research remain against a margin of 4x90+30, so the loop stops and asks for the final JSON object
            # with the whole remaining 510 s. A 360 s round leaves the 240 s reserve untouched.
            clock = 1000
            requests = []
            run = self.ledger.admit([{**pin("separate-defects", routes=[route], iterations=8), "tokens": 20000}])
            def infer(rid, route, messages, cap, *, timeout, tools=None):
                nonlocal clock
                requests.append((bool(tools), timeout, messages[-1]["content"]))
                if tools:
                    clock += durations[len(requests)-1]
                    msg = dict(role="assistant", tool_calls=[dict(id=rid, type="function", function=dict(
                        name="inspect_source", arguments=json.dumps(dict(command="ls", then_answer=False))))])
                else:
                    msg = dict(role="assistant", content=json.dumps(answer()))
                return rid, route, 50, 40, [dict(finish_reason="tool_calls" if tools else "stop", message=msg)]

            results = []
            def tool(source, function, deadline):
                self.assertEqual(deadline, 1360)
                if clock >= deadline:
                    with patch("sofa.research.sandbox_command", return_value=[]), \
                            patch("sofa.research.subprocess.run") as proc:
                        value, last = inspect(source, function, deadline)
                        proc.assert_not_called()
                        self.assertIn("skipped", value)
                        return value, last
                return {"exit_code": 0, "output": "fixture"}, False
            with patch("sofa.gateway.time.monotonic", side_effect=lambda: clock), patch("sofa.research.inspect", tool):
                _completion(self.ledger, run, route, Mock(infer=infer), [{"role": "user", "content": "Classify."}],
                            None, Path("fixture"), lambda event, **kw: results.append(kw["body"]), {}, 1600, 240)
            self.assertEqual([r[:2] for r in requests],
                             [(True, 360), (False, 510)] if len(durations) == 2
                             else [(True, 360), (False, 240)])
            self.assertIn("Research time left: 360 seconds", requests[0][2])
            self.assertIn("Stop research", requests[-1][2])
            self.assertIn(f"Time left in this step: {600 - durations[0]} seconds. Stop research", requests[-1][2])
            self.assertEqual(len(results), 1)   # one research round ran its one tool call
            self.assertTrue(all(r["state"] == "settled" for r in self.ledger.usage(run)))
            self.ledger.complete(run, answer())
            self.ledger.published(run)


class PlanningMeteringTests(unittest.TestCase):
    """Sensor for the priced planner route: the real bundle wires planner_rates into the
    strata route, admission reserves the budget class USD, worst-case requests stay under
    that ceiling, and settlement charges the actual tokens."""

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "ledger.sqlite"
        self.ledger = Ledger.create(self.path, 1, 2)
        self.addCleanup(self.ledger.close)  # the reused connection holds the file until it is closed

    def test_priced_planner_route_reserves_and_settles_actuals(self):
        from diwan import zero_rate
        from sofa.profile import ROOT, load_profile, resource
        from sofa.runner import bundle_for_step

        p, versions = load_profile()

        def pinned(name):
            return resource(ROOT, name).read_bytes().decode("utf-8-sig")

        settings = dict(strata_model="openrouter/deepseek-v4.1-flash",
                        planner_rates={"input": 1e-6, "output": 2e-6}, copilot_variants={},
                        budget_classes={name: dict(tokens=600000, usd=.5) for name in
                                        ("minimal", "standard", "generous")},
                        host_limits=dict(cpu=2, memory_bytes=1, min_free_memory_bytes=0,
                                         workspace_bytes=1, min_free_disk_bytes=0),
                        step_timeout=600, gate_timeout=3600, recent_closed_window=86400,
                        diagnostic_task_limit=3)
        bundle = bundle_for_step(settings, p, versions, "fixture", pinned,
                                 process="imported-refactoring", step="plan-tasks",
                                 gate_owner="planner-owner")
        self.assertEqual(bundle["reserve_usd"], .5)
        route, = bundle["routes"]
        self.assertEqual(route["provider"], "strata")
        self.assertEqual(route["model"], "openrouter/deepseek-v4.1-flash")
        self.assertEqual((route["input_usd_per_token"], route["output_usd_per_token"]), (1e-6, 2e-6))
        self.assertFalse(zero_rate(route))
        run = self.ledger.admit([{"item": "priced-plan", "family": "priced-plan",
                                  "step": bundle["step"], "routes": [route],
                                  "reserve_usd": bundle["reserve_usd"],
                                  "tokens": bundle["tokens"],
                                  "iterations": bundle["iterations"]}])
        self.assertEqual(self.ledger.get(run)["ceiling"], units(.5))
        rid = self.ledger.begin_request(run, route, 400, 200)
        self.ledger.settle(rid, "receipt-priced", route, 100, 50)
        with self.assertRaisesRegex(Refused, "request exceeds step reservation"):
            self.ledger.begin_request(run, route, 499900, 1000)
        usage, = self.ledger.usage(run)
        self.assertEqual((usage["input"], usage["output"], usage["state"]), (100, 50, "settled"))
        self.assertEqual(usage["cost"], units(.0002))
        self.assertGreater(usage["cost"], 0)

    def test_a_metered_route_without_operator_budget_classes_still_reserves(self):
        # budget_classes is optional; the default must still cover a metered route's worst case, or every
        # request is refused with "request exceeds step reservation or model cap" against a zero reserve.
        from sofa.profile import ROOT, load_profile, resource
        from sofa.runner import bundle_for_step, reserve_classes
        from diwan import zero_rate

        rates = {"input": 5e-08, "output": 3e-07}
        self.assertEqual(reserve_classes({}, (0, 0))["standard"]["usd"], 0)
        classes = reserve_classes({}, tuple(rates.values()))
        self.assertGreater(classes["standard"]["usd"], 0)
        self.assertEqual([classes[n]["tokens"] for n in ("minimal", "standard", "generous")],
                         [1 << 20, 2 << 20, 3 << 20])

        p, versions = load_profile()
        settings = dict(strata_model="openrouter/deepseek-v4.1-flash", planner_rates=rates, copilot_variants={},
                        budget_classes=classes, host_limits=dict(cpu=2, memory_bytes=1, min_free_memory_bytes=0,
                        workspace_bytes=1, min_free_disk_bytes=0), step_timeout=600, gate_timeout=3600,
                        recent_closed_window=86400, diagnostic_task_limit=3)
        bundle = bundle_for_step(settings, p, versions, "fixture",
                                 lambda n: resource(ROOT, n).read_bytes().decode("utf-8-sig"),
                                 process="imported-refactoring", step="plan-tasks", gate_owner="owner")
        route, = bundle["routes"]
        self.assertFalse(zero_rate(route))
        self.assertGreater(bundle["reserve_usd"], 0)
        run = self.ledger.admit([{"item": "metered-plan", "family": "metered-plan", "step": bundle["step"],
                                  "routes": [route], "reserve_usd": bundle["reserve_usd"],
                                  "tokens": bundle["tokens"], "iterations": bundle["iterations"]}])
        # The dearest worst case (the whole token budget billed at the output rate) fits the reserve.
        self.assertTrue(self.ledger.begin_request(run, route, 1, bundle["tokens"] - 1))


class ScopeCheckBundleGuard(unittest.TestCase):
    """Protect-tests guards for the scope-check rebind: four cases, one per guarded fact.
    test_scope_check_step_bundles_the_scope_check_skill guards C2: the enhancement
    scope-check step bundles the scope-check skill with its SKILL.md version.
    test_classify_step_keeps_the_classify_work_items_skill guards C2: classify keeps
    classify-work-items. test_the_sofa_profile_binds_the_scope_check_skill guards C3:
    load_profile resolves exactly one scope-check/SKILL.md whose metadata name matches
    the skill id; the pre-existing tests.sofa.test_profile profile case also fails
    under the same C3 mutation and is left untouched.
    test_scope_check_gate_route_and_contract_stay_unchanged guards C9: the enhancement
    out-of-scope gate route and the scope-check contract wording stay byte-identical."""

    def test_scope_check_step_bundles_the_scope_check_skill(self):
        from sofa.profile import load_profile

        p, versions = load_profile(name="sofa")
        self.assertEqual(p["steps"]["scope-check"]["skill"], "scope-check")
        # The rebind keeps the step's inputs and cost band: config/process/process.sofa.yaml:140-141.
        self.assertEqual(p["steps"]["scope-check"]["requires"], ["item", "item.problem"])
        self.assertEqual(p["steps"]["scope-check"]["cost"], "s")
        bundle = _bundle(_planning_settings(131072), "enhancement", "scope-check", profile="sofa")
        self.assertEqual(bundle["skill"], "scope-check")
        self.assertTrue(any("/scope-check/SKILL.md" in key for key in versions))

    def test_classify_step_keeps_the_classify_work_items_skill(self):
        bundle = _bundle(_planning_settings(131072), profile="sofa",
                         process="internal-defect", step="classify")
        self.assertEqual(bundle["skill"], "classify-work-items")

    def test_the_sofa_profile_binds_the_scope_check_skill(self):
        # C3 sensor: the sofa profile loads with the scope-check skill bound; its
        # SKILL.md resolves exactly once and the metadata name matches the skill id.
        from sofa.profile import ROOT, load_profile, resource

        p, versions = load_profile(name="sofa")
        self.assertEqual(p["steps"]["scope-check"]["skill"], "scope-check")
        keys = [key for key in versions if key.endswith("/scope-check/SKILL.md")]
        self.assertEqual(len(keys), 1)
        raw = resource(ROOT, keys[0]).read_bytes().decode("utf-8-sig")
        lines = raw.splitlines()
        self.assertEqual(lines[0], "---")
        closing = lines.index("---", 1)
        self.assertIn("name: scope-check", "\n".join(lines[1:closing]))

    def test_scope_check_gate_route_and_contract_stay_unchanged(self):
        from sofa.planning import CONTRACTS
        from sofa.profile import load_profile

        p, _ = load_profile(name="sofa")
        process = next(proc for proc in p["processes"] if proc["name"] == "enhancement")
        self.assertEqual(process["routes"]["scope-check"], {"out-of-scope": "human-gate"})
        self.assertEqual(
            CONTRACTS["scope-check"],
            "Return in_scope (boolean), reason and evidence. An internal out-of-scope item names the scope "
            "change to ask the product owner; an external one closes with an "
            "explanation to the reporter.")


class ScopeCheckVocabularyGuard(unittest.TestCase):
    """protect-tests guards for the scope-check vocabulary narrowing (sofa-477f8de0d1ecf89b0882dc858a56b24e).
    Every failure condition claimed here names the assertion that catches it:
    test_scope_check_prompt_carries_the_skill_and_no_classification_vocabulary guards C1: the
    scope-check prompt carries the scope-check skill text and none of the classification
    vocabulary headings. test_dedupe_and_classify_keep_their_vocabulary guards C2 and C6: its
    dedupe assertion requires no Project vocabulary block, its classify assertion requires the
    full one, and its classify-indirect assertions require that same full vocabulary, so a
    sweep adding only classify-indirect to the empty branch fails it (src/sofa/runner.py:163-168).
    test_classify_indirect_keeps_the_full_project_vocabulary guards C1/C2/C6 with the
    reproduction's own process and step pair. test_the_guard_docstring_claims_stay_backed_by_an_assertion
    guards C3: this docstring names classify-indirect only while the cases above bundle that
    step and assert its vocabulary. test_scope_check_answer_schema_requires_only_in_scope_and_reason
    guards C4: the scope-check output schema keeps exactly in_scope (boolean) and reason
    (string)."""

    def test_scope_check_prompt_carries_the_skill_and_no_classification_vocabulary(self):
        # C1 sensor: bundle_for_step(process="enhancement", step="scope-check") must carry
        # the scope-check skill text and inject neither the Project vocabulary heading nor
        # any classify/severity/risk/cost/priority rating block. Fails while the dedupe-only
        # empty branch at src/sofa/runner.py:156 has not been extended to scope-check,
        # because the classification vocabulary is then appended after that heading.
        bundle = _bundle(_planning_settings(131072), "enhancement", "scope-check", profile="sofa")
        self.assertIn("Scope-check", bundle["prompt"])
        for heading in ("Project vocabulary:", "Classify severity", "Classify risk",
                        "Estimate implementation cost", "Derive priority"):
            self.assertNotIn(heading, bundle["prompt"])

    def test_dedupe_and_classify_keep_their_vocabulary(self):
        # Boundary the change promises to keep: the exemption stays on dedupe (its prompt
        # still gets no Project vocabulary block) and classify keeps the full classification
        # vocabulary. Fails if the branch is rewritten instead of extended (dedupe loses the
        # exemption) or if classify/classify-indirect are swept into the exemption.
        dedupe = _bundle(_planning_settings(131072), "internal-intake", "dedupe", profile="sofa")
        self.assertNotIn("Project vocabulary:", dedupe["prompt"])
        classify = _bundle(_planning_settings(131072), "internal-defect", "classify", profile="sofa")
        self.assertIn("Project vocabulary:", classify["prompt"])
        # C2/C6 sensor: classify-indirect keeps classify's full vocabulary. A sweep that adds
        # only classify-indirect to the empty-vocabulary branch of src/sofa/runner.py drops
        # this heading while the dedupe and classify assertions above stay green.
        indirect = _bundle(_planning_settings(131072), profile="sofa",
                           process="imported-refactoring", step="classify-indirect")
        self.assertIn("Project vocabulary:", indirect["prompt"])
        self.assertIn("dispositions", indirect["prompt"])
        self.assertIn("report_ranks", indirect["prompt"])

    def test_scope_check_answer_schema_requires_only_in_scope_and_reason(self):
        # C4 sensor: answer_schema(bundle) for scope-check requires exactly in_scope
        # (boolean) and reason (string) beside the common retrospective and hand-over
        # blocks. Fails if the schema gains a key (e.g. evidence) or a field type changes.
        from sofa.runner import answer_schema

        bundle = _bundle(_planning_settings(131072), "enhancement", "scope-check", profile="sofa")
        schema = answer_schema(bundle)
        self.assertEqual(set(schema["properties"]) - {"handover", "retrospective"}, {"in_scope", "reason"})
        self.assertEqual(set(schema["required"]) - {"handover", "retrospective"}, {"in_scope", "reason"})
        self.assertEqual(schema["properties"]["in_scope"], {"type": "boolean"})
        self.assertEqual(schema["properties"]["reason"], {"type": "string"})

    def test_classify_indirect_keeps_the_full_project_vocabulary(self):
        # C1/C2/C6 guard: classify-indirect must keep the full classification
        # vocabulary exactly like classify, so sweeping it into the empty-vocabulary
        # branch shared by dedupe and scope-check fails loudly. The dedupe and
        # classify assertions re-pin the unrated routing boundary in
        # src/sofa/runner.py that this change promises to leave unchanged; the
        # classify-indirect assertions are the sensor the reproduction asked for
        # (tests/sofa/test_classify_indirect_vocabulary_repro.py) and no registered
        # case provided.
        from sofa.profile import ROOT, load_profile, resource
        from sofa.runner import bundle_for_step

        p, versions = load_profile()

        def pinned(name):
            return resource(ROOT, name).read_bytes().decode("utf-8-sig")

        def bundle(step, process):
            return bundle_for_step(_planning_settings(131072), p, versions, "fixture", pinned,
                                   process=process, step=step, gate_owner="owner")

        indirect = bundle("classify-indirect", "imported-refactoring")
        self.assertIn("Project vocabulary:", indirect["prompt"])
        self.assertIn("dispositions", indirect["prompt"])
        self.assertIn("report_ranks", indirect["prompt"])
        dedupe = bundle("dedupe", "internal-intake")
        self.assertNotIn("Project vocabulary:", dedupe["prompt"])
        classify = bundle("classify", "internal-defect")
        self.assertIn("Project vocabulary:", classify["prompt"])
        self.assertIn("report_ranks", classify["prompt"])

    def test_the_guard_docstring_claims_stay_backed_by_an_assertion(self):
        # C3 guard, ScopeCheckBundleGuard docstring pattern: the class docstring may name the
        # classify-indirect vocabulary condition only while a case in this class bundles that
        # step and asserts the Project vocabulary heading. Both directions are asserted so a
        # docstring claim and its sensor cannot drift apart: a docstring naming the condition
        # with no backing assertion fails, and an assertion the docstring stopped naming fails.
        import inspect

        doc = inspect.getdoc(type(self)) or ""
        case = inspect.getsource(ScopeCheckVocabularyGuard.test_dedupe_and_classify_keep_their_vocabulary)
        self.assertIn("classify-indirect", doc)
        self.assertIn('step="classify-indirect"', case)
        self.assertIn('"Project vocabulary:"', case)
        self.assertTrue(doc.strip(), "the class docstring states why each guard case exists")


class LedgerRemainingTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.ledger = Ledger.create(Path(tmp.name) / "ledger.sqlite", 1, 2)
        self.addCleanup(self.ledger.close)
        self.route = {"provider": "strata", "model": "m", "version": "m", "options": {},
                      "input_usd_per_token": 1e-6, "output_usd_per_token": 2e-6, "max_output_tokens": 100}

    def test_remaining_is_the_pool_cap_less_settled_spend(self):
        self.assertEqual(self.ledger.remaining(), (1.0, 2.0))
        run = self.ledger.admit([{"item": "i", "family": "i", "step": "s", "routes": [self.route],
                                  "reserve_usd": 0.5, "tokens": 1000, "iterations": 1}])
        request = self.ledger.begin_request(run, self.route, 10, 5)
        self.ledger.settle(request, "receipt-remaining", self.route, 10, 5)
        soft, hard = self.ledger.remaining()
        self.assertAlmostEqual(soft, 1.0 - 2e-5)   # 10*1e-6 + 5*2e-6 settled
        self.assertAlmostEqual(hard, 2.0 - 2e-5)


class PlannerContextTokenTests(unittest.TestCase):
    # C4: per-alias context_tokens lands on the strata route; an alias without a positive entry is refused
    # by name before admission, so no ledger row and no reservation can be created for it.
    def test_context_tokens_land_on_the_strata_route_and_a_missing_alias_is_refused(self):
        from diwan import identity
        from sofa import project_config

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            (folder / "planner-timing.json").write_text(json.dumps({
                "alias-a": {"timeout": 600, "context_tokens": 131072},
                "alias-b": {"timeout": 600, "context_tokens": 65536},
                "alias-no-window": {"timeout": 600}}))
            with patch.object(project_config, "MODELS", folder):
                self.assertEqual(project_config.context_tokens("alias-a"), 131072)
                self.assertEqual(project_config.context_tokens("alias-b"), 65536)
                self.assertNotEqual(project_config.context_tokens("alias-a"),
                                    project_config.context_tokens("alias-b"))
                with self.assertRaisesRegex(Refused, "alias-missing"):
                    project_config.context_tokens("alias-missing")
                with self.assertRaisesRegex(Refused, "alias-no-window"):
                    project_config.context_tokens("alias-no-window")

        settings = dict(strata_model="alias-a", context_tokens=131072, planner_rates={"input": 0, "output": 0},
                        copilot_variants={},
                        budget_classes={name: dict(tokens=1024, usd=0)
                                        for name in ("minimal", "standard", "generous")},
                        host_limits=dict(cpu=1, memory_bytes=1, min_free_memory_bytes=0, workspace_bytes=1,
                                         min_free_disk_bytes=0),
                        step_timeout=60, gate_timeout=60, recent_closed_window=60, diagnostic_task_limit=1)
        bundle = _bundle(settings, "imported-refactoring", "plan-tasks")
        route, = bundle["routes"]
        self.assertEqual(route["context_tokens"], 131072)
        self.assertEqual(identity({**route, "context_tokens": 1}), identity({**route, "context_tokens": 2}))


class ContextTokensGuard(unittest.TestCase):
    # protect-tests guards for C4 and C10. Each case fails for the wrong change named in its guard entry.
    def test_the_strata_route_carries_the_per_model_context_tokens(self):
        # C4: the strata route's context_tokens comes from the alias's planner-timing.json entry via
        # settings, never from the step token budget; the value stays outside the route identity; an alias
        # without a positive integer entry is refused by name before the ledger admits a run.
        from sofa import project_config

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            (folder / "planner-timing.json").write_text(json.dumps({
                "alias-a": {"timeout": 600, "context_tokens": 131072},
                "alias-b": {"timeout": 600, "context_tokens": 65536},
                "alias-no-window": {"timeout": 600},
                "alias-zero": {"timeout": 600, "context_tokens": 0}}))
            with patch.object(project_config, "MODELS", folder):
                self.assertEqual(project_config.context_tokens("alias-a"), 131072)
                self.assertEqual(project_config.context_tokens("alias-b"), 65536)
                self.assertNotEqual(project_config.context_tokens("alias-a"),
                                    project_config.context_tokens("alias-b"))
                for alias in ("alias-missing", "alias-no-window", "alias-zero"):
                    with self.assertRaisesRegex(Refused, alias):
                        project_config.context_tokens(alias)

        settings = dict(strata_model="alias-a", context_tokens=131072, planner_rates={"input": 0, "output": 0},
                        copilot_variants={},
                        budget_classes={name: dict(tokens=1024, usd=0)
                                        for name in ("minimal", "standard", "generous")},
                        host_limits=dict(cpu=1, memory_bytes=1, min_free_memory_bytes=0, workspace_bytes=1,
                                         min_free_disk_bytes=0),
                        step_timeout=60, gate_timeout=60, recent_closed_window=60, diagnostic_task_limit=1)
        bundle = _bundle(settings, "imported-refactoring", "plan-tasks")
        route, = bundle["routes"]
        self.assertEqual(route["context_tokens"], 131072)
        self.assertNotEqual(route["context_tokens"], 1024)  # 1024 is this test's budget['tokens']
        self.assertEqual(identity({**route, "context_tokens": 1}), identity({**route, "context_tokens": 2}))

    def test_shipped_config_and_readme_pin_the_per_variant_context_tokens(self):
        # C10: every shipped planner/classifier alias declares a positive integer context_tokens, and the
        # operator README documents the key with the missing-key refusal rule beside it.
        from sofa import project_config
        rows = project_config.read_json(project_config.local_file(project_config.MODELS, "planner-timing.json"))
        self.assertIsInstance(rows, dict)
        self.assertTrue(rows)
        for alias, entry in rows.items():
            with self.subTest(alias=alias):
                self.assertIsInstance(entry, dict)
                self.assertIn("context_tokens", entry)
                self.assertIs(type(entry["context_tokens"]), int)
                self.assertGreater(entry["context_tokens"], 0)
        readme = (project_config.SHARED / "config" / "process" / "README.md").read_text(encoding="utf-8")
        self.assertIn("context_tokens", readme)
        self.assertIn("positive integer", readme)
        self.assertIn("refused", readme)


class PlannerContextTokenRefusalTests(unittest.TestCase):
    # The two failure branches C4 promises: an unusable timing file and a bad route setting both fail closed
    # with a Refused naming what is wrong, before ledger.admit, so no run row and no reservation exist.
    def test_unreadable_timing_file_is_a_refusal_naming_the_model(self):
        # Guard for the file branch: a missing or unparsable planner-timing.json becomes a Refused naming the
        # model, not a raw OSError/ValueError, and a bool entry is not a positive integer window.
        from sofa import project_config

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            with patch.object(project_config, "MODELS", folder):
                with self.assertRaisesRegex(Refused, "alias-a"):
                    project_config.context_tokens("alias-a")
            (folder / "planner-timing.json").write_text("{not json", encoding="utf-8")
            with patch.object(project_config, "MODELS", folder):
                with self.assertRaisesRegex(Refused, "alias-a"):
                    project_config.context_tokens("alias-a")
            (folder / "planner-timing.json").write_text(
                json.dumps({"alias-a": {"timeout": 600, "context_tokens": True}}), encoding="utf-8")
            with patch.object(project_config, "MODELS", folder):
                with self.assertRaisesRegex(Refused, "alias-a"):
                    project_config.context_tokens("alias-a")

    def test_a_non_positive_settings_window_is_refused_by_the_route_builder(self):
        # Guard for the runner branch: settings carrying a bad context_tokens are a Refused naming the value,
        # so a caller outside plan() cannot put a bogus window on the strata route.
        for bad in (0, -5, True, "131072", 1.5):
            with self.subTest(context_tokens=bad), self.assertRaisesRegex(Refused, "positive integer"):
                _bundle(_planning_settings(bad), "imported-refactoring", "plan-tasks")


class PlannerSettingsContextTokensTests(unittest.TestCase):
    # C4 end to end: the settings plan() builds for the strata route take context_tokens from
    # planner-timing.json's entry for op["model"], so dropping that hop leaves the route without one.
    def test_planner_settings_carry_the_alias_window_onto_the_strata_route(self):
        from sofa import project_config
        from sofa.project_planner import planner_settings

        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp).resolve()
            (folder / "planner-timing.json").write_text(json.dumps({
                "alias-a": {"timeout": 600, "context_tokens": 131072},
                "alias-b": {"timeout": 600, "context_tokens": 65536}}), encoding="utf-8")
            with patch.object(project_config, "MODELS", folder):
                self.assertEqual(planner_settings({"model": "alias-a", "timeout": 600})["context_tokens"], 131072)
                self.assertEqual(planner_settings({"model": "alias-b", "timeout": 600})["context_tokens"], 65536)
                with self.assertRaisesRegex(Refused, "alias-missing"):
                    planner_settings({"model": "alias-missing", "timeout": 600})
                settings = planner_settings({"model": "alias-a", "timeout": 600})
                bundle = _bundle(settings, "imported-refactoring", "plan-tasks")
        route, = bundle["routes"]
        self.assertEqual(route["context_tokens"], 131072)


class SearchRefusalRuleNamingGuard(unittest.TestCase):
    """protect-tests guards for naming each failing search_issues rule in the refusal.

    BAD_INPUTS holds one distinct bad input per validation cause of search()
    (src/sofa/research.py:63-73). C1: test_every_search_refusal_cause_still_refuses.
    C2: test_search_refusal_messages_are_pairwise_distinct. C3:
    test_search_refusal_prefix_and_clause_are_stable. C5:
    test_search_refusal_never_echoes_values_and_caps_the_key. C6 is carried by the
    existing test_dedupe_can_search_the_tracker_but_only_name_issues_it_was_shown;
    test_valid_search_keeps_the_return_shape adds only its unpinned shape half and
    test_empty_query_with_a_filter_stays_valid pins the empty-query-with-a-filter
    boundary. C2, C3 and C5 stay red against the unchanged tree by design: they
    state the contract the change must implement, never today's output.
    """

    PREFIX = "invalid search_issues arguments"
    BAD_INPUTS = [
        ("args-not-object", "7"),
        ("missing-then-answer", '{"query": "x"}'),
        ("unexpected-key", json.dumps({"query": "x", "then_answer": True, "extra": 1})),
        ("then-answer-not-bool", json.dumps({"query": "x", "then_answer": "yes"})),
        ("query-not-string", json.dumps({"query": 1, "then_answer": True})),
        ("query-too-long", json.dumps({"query": "a" * 2001, "then_answer": True})),
        ("query-nul", json.dumps({"query": "a\x00b", "then_answer": True})),
        ("path-not-string", json.dumps({"path": 1, "then_answer": True})),
        ("path-empty", json.dumps({"path": "  ", "then_answer": True})),
        ("path-nul", json.dumps({"path": "a\x00", "then_answer": True})),
        ("path-too-long", json.dumps({"path": "p" * 4097, "then_answer": True})),
        ("labels-not-list", json.dumps({"labels": "x", "then_answer": True})),
        ("labels-too-many", json.dumps({"labels": ["l%d" % i for i in range(9)], "then_answer": True})),
        ("label-not-string", json.dumps({"labels": [1], "then_answer": True})),
        ("label-empty", json.dumps({"labels": ["  "], "then_answer": True})),
        ("label-too-long", json.dumps({"labels": ["L" * 129], "then_answer": True})),
        ("label-nul", json.dumps({"labels": ["a\x00b"], "then_answer": True})),
        ("label-charset", json.dumps({"labels": ["a b!"], "then_answer": True})),
        ("closed-invalid", json.dumps({"query": "x", "closed": "all", "then_answer": True})),
        ("seconds-not-int", json.dumps({"query": "x", "closed_within_seconds": 1.5, "then_answer": True})),
        ("seconds-negative", json.dumps({"query": "x", "closed_within_seconds": -1, "then_answer": True})),
        ("no-filter", '{"query": " ", "then_answer": true}'),
    ]

    def refusals(self):
        from sofa.research import search

        def tracker(*_args, **_kwargs):
            raise AssertionError("a bad search_issues input must refuse before the tracker runs")

        found = []
        for name, raw in self.BAD_INPUTS:
            with self.assertRaises(Refused, msg=name) as caught:
                search(tracker, {"name": "search_issues", "arguments": raw})
            found.append((name, str(caught.exception)))
        return found

    def test_every_search_refusal_cause_still_refuses(self):
        # C1: one distinct bad input per cause; each must still raise Refused, so
        # splitting the compound guards into per-rule raises drops no condition.
        self.assertGreaterEqual(len(self.refusals()), 20)

    def test_search_refusal_messages_are_pairwise_distinct(self):
        # C2: no two refusal causes share byte-identical text. Red today: every
        # raise emits the same bare "invalid search_issues arguments".
        messages = [text for _name, text in self.refusals()]
        self.assertEqual(len(set(messages)), len(messages))

    def test_search_refusal_prefix_and_clause_are_stable(self):
        # C3: the prefix stays byte-stable, exactly one ": " clause follows, the
        # clause starts lowercase, and the documented rules keep their clause text.
        exact = {"missing-then-answer": "missing argument then_answer",
                 "unexpected-key": "unexpected argument extra",
                 "then-answer-not-bool": "then_answer must be a boolean",
                 "query-not-string": "query must be a string",
                 "query-too-long": "query over 2000 characters",
                 "query-nul": "query contains NUL",
                 "path-not-string": "path must be a string",
                 "path-empty": "path empty after stripping",
                 "path-nul": "path contains NUL",
                 "labels-not-list": "labels must be a list",
                 "label-not-string": "labels element must be a string",
                 "label-empty": "labels element empty after stripping",
                 "label-nul": "labels element contains NUL",
                 "no-filter": "query empty after stripping"}
        field = {"args-not-object": "argument", "path-too-long": "path",
                 "labels-too-many": "labels", "label-too-long": "labels",
                 "label-charset": "labels", "closed-invalid": "closed",
                 "seconds-not-int": "closed", "seconds-negative": "closed"}
        for name, text in self.refusals():
            self.assertTrue(text.startswith(self.PREFIX), name)
            rest = text[len(self.PREFIX):]
            self.assertTrue(rest.startswith(": "), name)
            self.assertEqual(rest.count(": "), 1, name)
            clause = rest[2:]
            self.assertTrue(clause and clause[0].islower(), name)
            if name in exact:
                self.assertEqual(clause, exact[name], name)
            else:
                self.assertIn(field[name], clause, name)

    def test_search_refusal_never_echoes_values_and_caps_the_key(self):
        # C5: a refused 2001-char query is never echoed; an unknown argument name
        # is echoed only as up to 40 printable characters; no control characters.
        for _name, text in self.refusals():
            self.assertTrue(text.isprintable(), repr(text))
        found = dict(self.refusals())
        self.assertNotIn("a" * 8, found["query-too-long"])
        key = "k" * 150 + "\x01" + "z" * 49
        from sofa.research import search
        raw = json.dumps({"query": "x", "then_answer": True, key: 1})
        with self.assertRaises(Refused) as caught:
            search(lambda *_args, **_kwargs: [], {"name": "search_issues", "arguments": raw})
        text = str(caught.exception)
        self.assertNotIn(key, text)
        self.assertIn("k" * 40, text)
        self.assertNotIn("k" * 41, text)
        self.assertNotIn("z", text)

    def test_valid_search_keeps_the_return_shape(self):
        # C6 companion: the happy path keeps {matches, total, truncated,
        # window_seconds} plus the then_answer echo; renaming refusals must not
        # disturb it. Green before the change.
        from sofa.research import search
        seen = []

        def tracker(query, **kwargs):
            seen.append((query, kwargs))
            return ["m1", "m2"]

        value, then_answer = search(tracker, {"name": "search_issues",
                                              "arguments": json.dumps({"query": "x", "then_answer": True})})
        self.assertEqual(value, {"matches": ["m1", "m2"], "total": 2, "truncated": False,
                                 "window_seconds": 0})
        self.assertIs(then_answer, True)
        self.assertEqual(seen, [("x", {})])

    def test_empty_query_with_a_filter_stays_valid(self):
        # Boundary: an empty query refuses only when no other filter is present;
        # path, labels and closed searches keep accepting an empty query.
        from sofa.research import search
        calls = []

        def tracker(*args, **kwargs):
            calls.append((args, kwargs))
            return []

        for arguments in ({"path": "src/x.py", "then_answer": False},
                          {"labels": ["a"], "then_answer": False},
                          {"closed": "only", "then_answer": False}):
            value, _flag = search(tracker, {"name": "search_issues",
                                            "arguments": json.dumps(arguments)})
            self.assertEqual(value["matches"], [])
        self.assertEqual(len(calls), 3)


def _planning_settings(context_tokens):
    return dict(strata_model="alias-a", context_tokens=context_tokens, planner_rates={"input": 0, "output": 0},
                copilot_variants={},
                budget_classes={name: dict(tokens=1024, usd=0) for name in ("minimal", "standard", "generous")},
                host_limits=dict(cpu=1, memory_bytes=1, min_free_memory_bytes=0, workspace_bytes=1,
                                 min_free_disk_bytes=0),
                step_timeout=60, gate_timeout=60, recent_closed_window=60, diagnostic_task_limit=1)


def _bundle(settings, process, step, gate_owner="owner", profile=None):
    """One step bundle for a guard case, built from a profile this call reloads.

    Every call re-reads the profile and returns a fresh bundle: no cache and no module-level state, so a
    later case cannot inherit a bundle an earlier case mutated. ``profile=None`` keeps the loader's own
    default, which is the profile each converted site asked for before this helper existed.
    """
    from sofa.profile import ROOT, load_profile, resource
    from sofa.runner import bundle_for_step
    p, versions = load_profile() if profile is None else load_profile(name=profile)
    return bundle_for_step(settings, p, versions, "fixture",
                           lambda name: resource(ROOT, name).read_bytes().decode("utf-8-sig"),
                           process=process, step=step, gate_owner=gate_owner)


class BundleSiteGuard(unittest.TestCase):
    """protect-tests guard for C1: the converted sites keep one shared pinned-loader lambda.

    Wrong change caught: a site reverts to an inline bundle_for_step(...) carrying its own
    pinned-loader lambda, or the helper disappears, so the lambda count rises above 1 and the
    six sites no longer share the one pinned loader.
    """

    def test_the_pinned_loader_lambda_survives_only_in_the_bundle_helper(self):
        text = Path(__file__).read_text(encoding="utf-8")
        # Needles are concatenated so this guard's own source never matches them.
        needle_lambda = ("lambda name: resource(ROOT, name)" + ".read_bytes()"
                         + ".decode(\"utf-8-sig\")")
        self.assertEqual(text.count(needle_lambda), 1)
        self.assertEqual(text.count("def _bundle" + "("), 1)
        self.assertGreaterEqual(text.count("_bundle" + "("), 12)


class BundleFreshnessGuard(unittest.TestCase):
    """protect-tests guard for C7: the helper reloads the profile and returns a fresh bundle per
    call, with no module-level cache or shared mutable state.

    Wrong change caught: a cache in _bundle, so every caller receives the same dict and one
    case's mutation leaks into every later case.
    """

    def test_the_bundle_helper_returns_a_fresh_bundle_on_every_call(self):
        first = _bundle(_planning_settings(131072), "imported-refactoring", "plan-tasks")
        first["skill"] = "mutated-marker"
        second = _bundle(_planning_settings(131072), "imported-refactoring", "plan-tasks")
        self.assertIsNot(second, first)
        self.assertEqual(second["skill"], "plan-and-tasks")
        self.assertIsNot(second["routes"][0], first["routes"][0])


class BundleSignatureGuard(unittest.TestCase):
    """protect-tests guard for C8: the change touches tests/sofa/test_runner.py only, so the
    runner helper keeps its exact signature.

    Wrong change caught: bundle_for_step's parameter list is edited, breaking the helper's
    positional call contract and the promised unchanged runner boundary.
    """

    def test_bundle_for_step_keeps_its_runner_signature(self):
        source = (Path(__file__).resolve().parents[2] / "src" / "sofa" / "runner.py").read_text(
            encoding="utf-8")
        self.assertIn(
            "def bundle_for_step(settings, p, versions, version, pinned, process, step, "
            "gate_owner):", source)


class TestPlanning(unittest.TestCase):
    """protect-tests guards for planning_order-driven served order
    (sofa-109855f97936e074ecc0e1e80b10e0e6). test_planning_steps_follow_the_declared_order
    guards C2: with scheduling.planning_order declared, project_planner.steps returns
    the emitted keys in the declared order, drops declared-but-unemitted keys, refuses
    an emitted key missing from the list, and keeps emission order without the key.
    test_controller_keeps_the_declared_step_order guards C3: ordered_steps() serves the
    configured dict order for planning queue maps, with no inferred reversal.
    test_controller_serves_commands_in_map_order guards C6: command workflows keep their
    configured order. C2 and C3 are red at base by design (pre-implementation
    acceptance tests); they go green on the candidate."""

    def _steps(self, planning_order):
        from sofa import project_planner
        profile = {
            "project": "fixture",
            "processes": [{"name": "internal-intake", "in": "internal-issues",
                           "graph": "separate-defects -> dedupe"}],
            "steps": {"separate-defects": {"mechanism": "model", "skill": "route-work-item"},
                      "dedupe": {"mechanism": "model", "skill": "identify-duplicates"}},
        }
        if planning_order is not None:
            profile["scheduling"] = {"planning_order": planning_order}
        op = {"timeout": 60, "model": "fixture-model"}
        versions = {"skills/route-work-item/SKILL.md": "v1",
                    "skills/identify-duplicates/SKILL.md": "v2"}
        bindings = (op, profile, dict.fromkeys(versions, "unused"), versions, "stamp",
                    "fixture", "fixture")
        template = {"processes": ["internal-intake"]}
        with (patch.object(project_planner, "bindings", return_value=bindings),
              patch.object(project_planner, "project_models", return_value={})):
            return project_planner.steps(Path("/fixture"), {"models": {}}, template)

    def test_planning_steps_follow_the_declared_order(self):
        # C2: the declared list, not graph emission, decides the served dict order.
        declared = ["internal-intake.dedupe", "internal-intake.separate-defects",
                    "implement.worktree"]
        steps = self._steps(declared)
        self.assertEqual(list(steps),
                         ["internal-intake.dedupe", "internal-intake.separate-defects"])
        raw = self._steps(None)
        self.assertEqual(list(raw),
                         ["internal-intake.separate-defects", "internal-intake.dedupe"])
        with self.assertRaisesRegex(ValueError, "internal-intake.dedupe"):
            self._steps(["internal-intake.separate-defects"])
        # Every undeclared emitted key is named in one message, so one config edit suffices.
        with self.assertRaisesRegex(ValueError,
                                    r"separate-defects.*dedupe|dedupe.*separate-defects"):
            self._steps([])
        # A present but empty list is not "no declared order": it declares nothing and must be refused.
        with self.assertRaisesRegex(ValueError, "scheduling.planning_order"):
            self._steps([])
        # A bare string is not a declared order either; refuse it by name, not with a bare KeyError.
        with self.assertRaisesRegex(ValueError, "scheduling.planning_order"):
            self._steps("internal-intake.dedupe")
        # A repeated key leaves the served position ambiguous: the position map would keep the
        # last index silently, so refuse it and name the repeated key.
        with self.assertRaisesRegex(ValueError, "repeats step key.*internal-intake.dedupe"):
            self._steps(["internal-intake.dedupe", "internal-intake.separate-defects",
                         "internal-intake.dedupe"])

    def test_controller_keeps_the_declared_step_order(self):
        # C3: queue maps are served in configured order; the served reversal lives in
        # planning_order, never inferred here. Red at base: controller.py:578 reverses.
        from sofa.controller import Controller
        planning = {"p.intake": dict(queue="q"), "p.dedupe": dict(queue="q"),
                    "p.plan-tasks": dict(queue="q")}
        self.assertEqual([n for n, _ in Controller(Path("/p"), {}, planning).ordered_steps()],
                         ["p.intake", "p.dedupe", "p.plan-tasks"])

    def test_controller_serves_commands_in_map_order(self):
        # C6: command workflows (no `queue`) keep their configured order, unchanged from
        # the assertion this case carries out of
        # test_planning_serves_the_step_nearest_ready_for_implementation_first.
        from sofa.controller import Controller
        commands = {"first": dict(command=["x"]), "second": dict(command=["y"])}
        self.assertEqual([n for n, _ in Controller(Path("/p"), {}, commands).ordered_steps()],
                         ["first", "second"])


class ProjectBriefInResearchPrompt(unittest.TestCase):
    """protect-tests guard for C7: the rewritten inspect_source description must state
    that the command runs as /bin/sh -c, that multiline and heredoc strings are valid
    shell input, and that tool-call markup is refused before execution. Red at base
    by design: the sentences describe the description the implement step must write,
    never today's output. The kept-token boundary stays with the existing
    InspectDescriptionContractGuard in tests/sofa/test_research.py."""

    def test_inspect_documents_shell_form(self):
        from sofa.research import INSPECT
        description = INSPECT["function"]["description"]
        self.assertIn("/bin/sh -c", description)
        self.assertIn("multiline", description)
        self.assertIn("heredoc", description)
        self.assertIn("tool-call markup is refused before execution", description)

    def test_inspect_hands_a_multiline_command_to_sh_unsplit(self):
        # C8 sensor: a multiline heredoc command reaches /bin/sh -c as one argv element, unsplit and accepted.
        # Fails if inspect_source starts tokenizing the command, refuses a newline, or stops selecting -c.
        from unittest.mock import Mock
        from sofa.research import inspect
        command = "cat <<'EOF'\nhello\nEOF\nprintf '%s\\n' 'a=1'\n"
        seen = []

        def run(argv, stdout, **kwargs):
            seen.append(list(argv))
            return Mock(returncode=0)

        function = {"name": "inspect_source",
                    "arguments": json.dumps(dict(command=command, then_answer=False))}
        with patch("sofa.research.sandbox_command", return_value=[]), \
                patch("sofa.research.subprocess.run", run):
            value, _ = inspect(Path("fixture"), function, time.monotonic() + 10)
        self.assertEqual(seen[0][-3:], ["/bin/sh", "-c", command])
        self.assertEqual(value, {"exit_code": 0, "output": "", "lines": 0, "truncated": False})


class ProjectBriefTests(unittest.TestCase):
    """Executing guard for project_brief (src/sofa/research.py): the helper's promises must
    be run by a check, not merely imported. project_brief is absent at base, so no
    pre-existing case can call it; these fixture trees are its only executing evidence.
    Covered: sorted package roots first then the three fixed skill directories, a git
    failure returning '' without raising, an empty listing returning '', and a small cap
    keeping lines within cap bytes with the '... (truncated)' marker."""

    def _repo(self, root, files, allow_empty=False):
        return repo(root, files, allow_empty=allow_empty)

    def test_brief_lists_sorted_package_roots_before_the_skill_directories(self):
        # A src/<name> without __init__.py is not a package root: it must not appear, or the
        # brief would name directories the research prompt cannot treat as packages.
        from sofa.research import project_brief

        with tempfile.TemporaryDirectory() as tmp:
            repo, revision = self._repo(Path(tmp).resolve(), {
                "src/sofa/__init__.py": "",
                "src/diwan/__init__.py": "",
                "src/ottoman/__init__.py": "",
                "src/no-package/module.py": "",
                "README.md": "fixture\n",
            })
            brief = project_brief(repo, revision)
        self.assertEqual(brief, "src/diwan\nsrc/ottoman\nsrc/sofa\n"
                                "config/skills/process\nconfig/skills/review\nconfig/skills/smell\n")
        self.assertNotIn("src/no-package", brief)
        self.assertLessEqual(len(brief.encode("utf-8")), 4096)

    def test_a_failing_git_call_returns_empty_text_without_raising(self):
        # Covers both branches of the refusal: ls-tree on an unknown revision, and a tree where
        # git itself fails. A raise here would crash the research prompt instead of omitting it.
        from sofa.research import project_brief

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            repo, _revision = self._repo(root, {"README.md": "fixture\n"})
            self.assertEqual(project_brief(repo, "0123456789abcdef0123456789abcdef01234567"), "")
            self.assertEqual(project_brief(root / "absent", "HEAD"), "")

    def test_an_empty_listing_returns_empty_text(self):
        from sofa.research import project_brief

        with tempfile.TemporaryDirectory() as tmp:
            repo, revision = self._repo(Path(tmp).resolve(), {}, allow_empty=True)
            self.assertEqual(project_brief(repo, revision), "")

    def test_a_small_cap_keeps_lines_within_cap_bytes_and_marks_the_cut(self):
        # cap=40 fits the marker (15 bytes) and two roots; roots stay first, the later skill
        # directories are dropped rather than the package map, and the marker is the last line.
        from sofa.research import project_brief

        with tempfile.TemporaryDirectory() as tmp:
            repo, revision = self._repo(Path(tmp).resolve(), {
                "src/diwan/__init__.py": "",
                "src/ottoman/__init__.py": "",
                "src/sofa/__init__.py": "",
            })
            brief = project_brief(repo, revision, cap=40)
        self.assertLessEqual(len(brief.encode("utf-8")), 40)
        self.assertTrue(brief.endswith("... (truncated)\n"))
        self.assertTrue(brief.startswith("src/diwan\n"))
        self.assertIn("src/ottoman\n", brief)
        self.assertNotIn("config/skills/smell\n", brief)



class CitationRefusalReaskGuard(unittest.TestCase):
    """protect-tests guard for C5 (sofa-f44b89ce2598384625e339e0b6c3669d): the runner step binds
    the research snapshot as tree exactly the way dispatch does -- a holder read at call time,
    set after entering the with snapshot block -- and validate_step forwards it to
    checked_output, so a citing answer is re-asked with the citation refusal and the citing
    reply never becomes the settled output. Wrong changes caught: the binding is dropped
    (validate_step resolves without the tree, or dispatch passes None), so this case sees one
    round instead of two; or the sparse worktree is bound instead of the snapshot root, so the
    README.md:1 citation that resolves at the snapshot root is wrongly refused and the step
    never settles.
    """

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "ledger.sqlite"
        self.ledger = Ledger.create(self.path, .11, .22)
        self.addCleanup(self.ledger.close)  # the reused connection holds the file until it is closed

    def test_a_citing_answer_is_reasked_with_the_citation_refusal(self):
        from contextlib import nullcontext
        import hashlib
        from unittest.mock import Mock

        from sofa.runner import dispatch

        # Drives the production call site, runner.dispatch, with the research snapshot mocked to a
        # fixture tree and the step contract (planning.checked_output) made permissive: the only
        # thing that can refuse the citing reply is the runner's own gate, bound to that snapshot.
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            root = Path(tmp).resolve()
            work, source, state = root / "work", root / "source", root / "state"
            for folder in (work, source, state):
                folder.mkdir()
            (source / "README.md").write_text("main\n", encoding="utf-8")
            revision = "a" * 40
            description = "Bind the base-revision snapshot as the tree."
            item = {"id": "sofa-tree", "title": "Pass the tree", "description": description,
                    "priority": 2, "status": "in_progress", "assignee": "fixture-actor",
                    "labels": ["sofa:q-internal-defects"],
                    "metadata": {"sofa": {
                        "schema_version": 1, "next_step": "design",
                        "source": {"path": "internal", "revision": revision,
                                   "entry_sha256": hashlib.sha256(description.encode()).hexdigest()}}}}
            store = Mock()
            store.issue.side_effect = lambda iid: {**item, "id": iid}
            store.memory_keys.return_value = []
            route = {"provider": "strata", "model": "local", "version": "fixture", "options": {},
                     "input_usd_per_token": 0, "output_usd_per_token": 0, "max_output_tokens": 100}
            bundle = {"queue": "internal-defects", "step": "design", "process": "enhancement",
                      "next": "plan-tasks", "version": "fixture", "skill": "design",
                      "skill_version": "v1", "tokens": 100000, "iterations": 3, "allowance": 2,
                      "source_path": "internal", "source_file": None, "timeout": 60,
                      "prompt": "fixture prompt",
                      "policy": {"ranks": {}, "severity": {}, "owner": "fixture-owner"},
                      "host_limits": {"cpu": 1, "memory_bytes": 1, "min_free_memory_bytes": 0,
                                      "workspace_bytes": 1, "min_free_disk_bytes": 0},
                      "routes": [route]}
            unverified = json.dumps({**answer(), "design": "see src/absent.py:1 for the layout"})
            verified = json.dumps({**answer(), "design": "cite README.md:1 for the layout"})
            refusals = []

            class StubBridge:
                """Stands in for the gateway bridge's corrective loop: the runner's validate closure is
                called from inside the mounted snapshot -- refusal first, then the re-ask."""

                def __init__(self, validate):
                    self.validate = validate

                def __enter__(self):
                    try:
                        self.validate(unverified)
                    except ValueError as exc:
                        refusals.append(str(exc))
                        self.validate(verified)   # the re-ask settles; the citing reply never does
                        raise
                    raise AssertionError("runner accepted a citation the base revision refutes")

                def __exit__(self, *exc):
                    return False

            def permissive(pin, item_arg, value, context, **kwargs):
                # A step contract that does not scan citations: only the runner's own gate refuses.
                return value

            ledger = Ledger.create(root / "ledger.sqlite", 1, 1)
            self.addCleanup(ledger.close)
            with patch("sofa.runner.worktree", return_value=work), \
                    patch("sofa.research.referenced_branches", return_value=[]), \
                    patch("sofa.research.snapshot", return_value=nullcontext(str(source))), \
                    patch("sofa.planning.checked_output", permissive), \
                    patch("sofa.planning.step_context", return_value={}), \
                    patch("sofa.runner.planning_input", return_value="fixture planning input"), \
                    patch("sofa.runner.bridge", lambda *args, **kwargs: StubBridge(kwargs["validate"])):
                with self.assertRaises(ValueError) as caught:
                    dispatch(ledger, store, Mock(), Mock(), bundle, routes=[route], output_cap=None,
                             checkout=root, state=state, transport=lambda **kwargs: verified,
                             owned=("sofa-tree", "fixture-actor"), research=True)
        self.assertEqual(str(caught.exception), "cited path absent at base revision: src/absent.py:1")
        self.assertEqual(refusals, ["cited path absent at base revision: src/absent.py:1"])
        self.assertFalse(store.project_step.called)   # the citing answer never advanced the item


class ValidateStepCitationGate(unittest.TestCase):
    """C5 sensor at the validate_step call site: the runner hands the base-revision snapshot to the
    gate, so a design citing a path the snapshot refutes is refused with resolve()'s own message --
    the text the corrective loop re-asks -- while the same output with no tree bound stays unchanged
    for a caller that has no snapshot. Wrong changes caught: the gate resolving without the tree, so
    the citing answer settles; or resolving against the sparse worktree instead of the snapshot root,
    so the f.py:1 citation that the snapshot root holds is wrongly refused.
    """

    def test_a_citation_absent_at_base_is_refused_and_a_present_one_accepted(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tree = Path(tmp.name)
        (tree / "f.py").write_text("a\nb\nc\n", encoding="utf-8")
        pin_ = {"step": "design", "policy": {}}
        item = {"metadata": {"sofa": {}}}
        bundle = {"step": "design"}
        absent = json.dumps({**answer(), "design": "see src/absent.py:1 for the layout"})
        present = json.dumps({**answer(), "design": "see f.py:1 for the layout"})

        def permissive(pin, item_arg, value, context, **kwargs):
            # A step contract that does not scan citations: only the runner's own gate can refuse.
            return value

        with patch("sofa.planning.checked_output", permissive):
            with self.assertRaises(ValueError) as caught:
                validate_step(pin_, item, bundle, {}, absent, tree=str(tree))
            self.assertEqual(str(caught.exception), "cited path absent at base revision: src/absent.py:1")
            self.assertEqual(validate_step(pin_, item, bundle, {}, present, tree=str(tree))["design"],
                             "see f.py:1 for the layout")
            # No snapshot bound: the gate cannot check, so a caller without one sees its output unchanged.
            self.assertEqual(validate_step(pin_, item, bundle, {}, absent)["design"],
                             "see src/absent.py:1 for the layout")
            # The retrospective and hand-over blocks are bookkeeping and are not scanned: they may cite
            # lines this very change adds, so a refusal there would refuse every later step's output.
            report_only = json.dumps({**answer(), "design": "keep the layout",
                                      "handover": {**answer()["handover"],
                                                   "verified": "see src/absent.py:1"}})
            self.assertEqual(validate_step(pin_, item, bundle, {}, report_only, tree=str(tree))["design"],
                             "keep the layout")


class DeliveryAnswerCitationScope(unittest.TestCase):
    """The runner's citation gate is aimed at answers that claim base-revision facts, not at an
    implementation answer carrying edits: an edit that creates a file absent at base would otherwise be
    refused as a false citation and re-asked until the step burnt its iterations. Wrong changes caught: the
    gate scanning every step key, so an implement answer naming its own new file never settles; the gate
    dropped for a planning answer, so C5's design refusal below stops happening; and the exemption keyed on
    the bare `edits` key rather than on the step, so a design reply carrying a stray `edits` field skips the
    gate.
    """

    def test_an_implement_answer_that_creates_a_file_is_not_refused(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tree = Path(tmp.name)
        (tree / "f.py").write_text("a\nb\nc\n", encoding="utf-8")
        item = {"metadata": {"sofa": {}}}

        def permissive(pin, item_arg, value, context, **kwargs):
            # The step contract does not scan citations here: only the runner's own gate can refuse.
            return value

        creating = json.dumps({**answer(), "edits": [
            {"path": "src/newmodule.py", "old": "", "new": "def f():\n    return 1\n"}]})
        with patch("sofa.planning.checked_output", permissive):
            out = validate_step({"step": "implement", "policy": {}}, item, {"step": "implement"}, {},
                                creating, tree=str(tree))
            self.assertEqual(out["edits"][0]["path"], "src/newmodule.py")
            # Boundary kept: a planning answer carries no edits, so the gate still refuses a citation the
            # snapshot refutes.
            with self.assertRaises(ValueError) as caught:
                validate_step({"step": "design", "policy": {}}, item, {"step": "design"}, {},
                              json.dumps({**answer(), "design": "see src/absent.py:1 for the layout"}),
                              tree=str(tree))
        self.assertEqual(str(caught.exception), "cited path absent at base revision: src/absent.py:1")

    def test_a_planning_answer_with_a_stray_edits_field_is_still_scanned(self):
        # Finding dc0509942b77: an `edits` key on a planning reply must not buy the exemption. The design
        # step's declared surface is not edits, so the refuted citation is refused whether a well-formed or a
        # malformed edits value rides along; only the step's own edits surface is exempt.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tree = Path(tmp.name)
        (tree / "f.py").write_text("a\n", encoding="utf-8")
        item = {"metadata": {"sofa": {}}}
        stray = json.dumps({**answer(), "design": "see src/absent.py:1 for the layout",
                            "edits": [{"path": "src/new.py", "old": "", "new": "x\n"}]})
        malformed = json.dumps({**answer(), "design": "see src/absent.py:1 for the layout",
                                "edits": ["garbage"]})

        def permissive(pin, item_arg, value, context, **kwargs):
            # The step contract does not scan citations here: only the runner's own gate can refuse.
            return value

        with patch("sofa.planning.checked_output", permissive):
            for text in (stray, malformed):
                with self.assertRaises(ValueError) as caught:
                    validate_step({"step": "design", "policy": {}}, item, {"step": "design"}, {},
                                  text, tree=str(tree))
                self.assertEqual(str(caught.exception),
                                 "cited path absent at base revision: src/absent.py:1")
            # The implement step keeps the exemption: there the edits surface is what the answer declares.
            out = validate_step({"step": "implement", "policy": {}}, item, {"step": "implement"}, {},
                                json.dumps({**answer(), "edits": [
                                    {"path": "src/newmodule.py", "old": "", "new": "def f():\n    return 1\n"}]}),
                                tree=str(tree))
            self.assertEqual(out["edits"][0]["path"], "src/newmodule.py")

    def test_a_merge_conflict_answer_that_creates_a_file_is_not_refused(self):
        # Finding dc0509942b77 boundary, second declared edits surface: the merge-conflict resolver's answer
        # names the files the merge creates, so it is exempt for the same reason an implement answer is.
        # Wrong change caught: EDIT_SURFACE left at {"implement"}, so a resolution naming src/newmodule.py is
        # refused as a false citation and re-asked until the step burnt its iterations.
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        tree = Path(tmp.name)
        (tree / "f.py").write_text("a\n", encoding="utf-8")
        item = {"metadata": {"sofa": {}}}
        resolving = json.dumps({**answer(), "edits": [
            {"path": "src/newmodule.py", "old": "", "new": "def f():\n    return 1\n"}]})

        def permissive(pin, item_arg, value, context, **kwargs):
            # The step contract does not scan citations here: only the runner's own gate can refuse.
            return value

        with patch("sofa.planning.checked_output", permissive):
            out = validate_step({"step": "merge-conflict", "policy": {}}, item,
                                {"step": "merge-conflict"}, {}, resolving, tree=str(tree))
        self.assertEqual(out["edits"][0]["path"], "src/newmodule.py")



