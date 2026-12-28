"""Acceptance guards for the possibly-absent sofa/task-* branch hint in the research prompt.

Contract (task sofa-8a9ea1e7fb21829d6d4de639a6f02177, criteria c1/c8/c9): the prompt builder
must not promise the item's branch "is available as origin/<branch>" unconditionally. It must
describe the branch as present only if the remote ref exists, tell the model to verify with
`git rev-parse --verify --quiet origin/<branch>` before diffing, and treat an absent ref as
outside this sandbox — its absence is not a question for a human.
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock, patch


_PRESENT_BRANCH = "sofa/task-sofa-" + "a" * 32
_ABSENT_BRANCH = "sofa/task-sofa-" + "b" * 32


def _git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True,
                          capture_output=True, text=True).stdout.strip()


def _sentences(text):
    return text.replace("\n", ". ").split(". ")

_ROOT = Path(__file__).resolve().parents[2]


class _LazySource:
    """Read production text at assertion time, never during test collection."""

    def __init__(self, name):
        self.name = name

    def _text(self):
        return (_ROOT / "src" / "sofa" / self.name).read_text(encoding="utf-8")

    def __contains__(self, needle):
        return needle in self._text()

    def count(self, needle):
        return self._text().count(needle)

    def index(self, needle):
        return self._text().index(needle)

    def __repr__(self):
        return "<lazy source %s>" % self.name


_GATEWAY = _LazySource("gateway.py")
_RUNNER = _LazySource("runner.py")


class TestResearchBranchAgreement(unittest.TestCase):
    """c1/c8/c9: prompt describes the item branch as possibly absent, with a verify instruction."""

    def test_possibly_absent_branch_has_verify_instruction(self):
        """c1: a rev-parse --verify instruction is present; the unconditional promise is gone."""
        self.assertIn("rev-parse --verify", _GATEWAY)
        self.assertIn("git rev-parse --verify --quiet origin/<branch>", _GATEWAY)
        self.assertIn("possibly-absent", _GATEWAY)
        self.assertNotIn("is available as origin/<branch>", _RUNNER)
        availability = "is available as origin/<branch>"
        conditional = "Only a branch the ref log marks fetched " + availability
        self.assertEqual(_GATEWAY.count(availability), _GATEWAY.count(conditional),
                         "availability wording must stay conditional on the fetched ref log")

    def test_branch_presence_is_described_as_conditional(self):
        """c8: the branch is described as present only if the remote ref exists."""
        self.assertIn("rev-parse --verify", _GATEWAY)
        self.assertTrue("only if" in _GATEWAY
                        or "Only a branch the ref log marks fetched" in _GATEWAY)
        availability = "is available as origin/<branch>"
        conditional = "Only a branch the ref log marks fetched " + availability
        self.assertEqual(_GATEWAY.count(availability), _GATEWAY.count(conditional),
                         "availability wording must stay conditional on the fetched ref log")

    def test_absent_branch_is_not_a_human_question(self):
        """c9: an absent ref is outside this sandbox, not a question for a human."""
        self.assertIn("outside this sandbox", _GATEWAY)
        self.assertIn("not a question for a human", _GATEWAY)

    def _run_research_dispatch(self):
        """Run one research dispatch with one present and one absent task branch."""
        from diwan import PROJECT_ACTOR, Ledger

        events, timeline, inferred = [], [], []

        def record(event, **fields):
            events.append((event, fields))
            timeline.append(("event", event))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            checkout = root / "checkout"
            checkout.mkdir()
            _git(checkout, "init", "-q")
            _git(checkout, "config", "user.email", "fixture@example.invalid")
            _git(checkout, "config", "user.name", "Fixture")
            _git(checkout, "config", "commit.gpgsign", "false")
            (checkout / "README.md").write_text("fixture\n", encoding="utf-8")
            _git(checkout, "add", "-A")
            _git(checkout, "commit", "-q", "-m", "fixture")
            revision = _git(checkout, "rev-parse", "HEAD")
            _git(checkout, "update-ref", "refs/remotes/origin/" + _PRESENT_BRANCH, revision)

            description = ("Diff `" + _PRESENT_BRANCH + "` and `" + _ABSENT_BRANCH +
                           "` against the revision.")
            item_id = "research-refs-item"
            row = {
                "id": item_id,
                "status": "in_progress",
                "assignee": PROJECT_ACTOR,
                "priority": 2,
                "title": "Research refs fixture",
                "description": description,
                "labels": ["sofa:q-internal-defects"],
                "metadata": {"sofa": {
                    "schema_version": 1,
                    "next_step": "classify",
                    "source": {"path": "internal", "revision": revision,
                               "entry_sha256": hashlib.sha256(
                                   description.encode()).hexdigest()},
                }},
            }
            store = Mock()

            def issue(iid):
                return row

            store.issue.side_effect = issue
            store.memory_keys.return_value = []
            route = {"provider": "strata", "model": "fixture-local", "version": "fixture",
                     "options": {}, "input_usd_per_token": 0, "output_usd_per_token": 0,
                     "max_output_tokens": 10000}
            bundle = {
                "step": "classify", "process": "internal-defect",
                "queue": "internal-defects", "next": "define-done",
                "version": "fixture", "skill": "fixture", "skill_version": "fixture",
                "tokens": 100000, "iterations": 8, "allowance": 2,
                "source_path": "internal", "source_file": None, "reserve_usd": 0,
                "prompt": "Classify the fixture.", "routes": [route],
                "host_limits": dict(cpu=0, memory_bytes=0, min_free_memory_bytes=0,
                                    workspace_bytes=0, min_free_disk_bytes=0),
                "timeout": 60, "policy": {"owner": "owner"},
            }
            ledger = Ledger.create(root / "ledger.sqlite", 1, 2)
            try:
                def infer(request, route_, messages, cap, **kwargs):
                    timeline.append(("infer", request))
                    inferred.append(json.loads(json.dumps(messages)))
                    return request, route_, 5, 5, [dict(
                        finish_reason="stop",
                        message=dict(role="assistant", content="{}"))]

                gateway = Mock()
                gateway.infer.side_effect = infer
                gateway.reset_at.return_value = None

                def transport(**kwargs):
                    from sofa.gateway import local_json
                    body, _ = local_json(
                        kwargs["base_url"] + "/chat/completions", {},
                        {"model": kwargs["model"], "max_tokens": 64,
                         "messages": [{"role": "user", "content": "Go."}]}, 5)
                    return body["choices"][0]["message"]["content"]

                source = root / "source"
                source.mkdir()
                snapshot_refs = []

                @contextmanager
                def fake_snapshot(_tree, _revision, refs=(), _upstream=None):
                    snapshot_refs.append(list(refs))
                    yield source

                state = root / "state"
                state.mkdir()
                tree = root / "tree"
                tree.mkdir()
                with (patch("sofa.runner._probe_capacity", return_value=None),
                      patch("sofa.runner._provision", return_value=tree),
                      patch("sofa.runner.planning_input", return_value=""),
                      patch("sofa.planning.step_context", return_value={}),
                      patch("sofa.runner.answer_schema", return_value={}),
                      patch("sofa.runner.validate_step", return_value={"ok": True}),
                      patch("sofa.research.snapshot", fake_snapshot)):
                    from sofa.runner import dispatch
                    run = dispatch(
                        ledger, store, Mock(), gateway, bundle, routes=[route],
                        output_cap=None, checkout=checkout, state=state,
                        transport=transport, owned=(item_id, PROJECT_ACTOR),
                        research=True, record=record)
                self.assertEqual(ledger.get(run)["state"], "done")
            finally:
                ledger.close()
            return events, timeline, inferred[0], snapshot_refs[0]

    def _research_prompt(self, messages):
        for message in messages:
            content = message.get("content")
            if (message.get("role") == "user" and isinstance(content, str)
                    and content.startswith("Before answering, inspect the relevant source")):
                return content
        raise AssertionError("no research instruction message reached inference")

    def _refs_event(self, events):
        found = [fields for event, fields in events if event == "research.refs"]
        self.assertEqual(len(found), 1, "expected exactly one research.refs step-log event")
        return found[0]

    def _prompt_ref_sets(self, prompt, fields):
        """Concrete sets come from the ref log; the prompt states the conditional rule."""
        self.assertIn("git rev-parse --verify --quiet origin/<branch>", prompt)
        self.assertIn("git diff origin/<branch>", prompt)
        self.assertIn("Only a branch the ref log marks fetched is available as origin/<branch>",
                      prompt)
        self.assertIn("A possibly-absent branch is not concluded by git diff", prompt)
        available = set(fields["fetched"])
        possibly_absent = set(fields["missing"])
        self.assertTrue(available.isdisjoint(possibly_absent))
        for branch in possibly_absent:
            self.assertNotIn("is available as origin/" + branch, prompt)
        return available, possibly_absent

    def test_research_records_requested_and_fetched_refs(self):
        """refs-event-emitted: one ordered event names requested, fetched and missing refs."""
        self.assertIn('record("research.refs"', _RUNNER)
        self.assertIn("requested=refs_requested", _RUNNER)
        self.assertIn("fetched=list(refs)", _RUNNER)
        self.assertIn("missing=[name for name in refs_requested if name not in refs]", _RUNNER)
        self.assertLess(_RUNNER.index('record("research.refs"'),
                        _RUNNER.index("read_issue = issue_detail_suppliers"))
        events, timeline, _messages, _snapshot_refs = self._run_research_dispatch()
        fields = self._refs_event(events)
        self.assertCountEqual(fields["requested"], [_PRESENT_BRANCH, _ABSENT_BRANCH])
        self.assertEqual(list(fields["fetched"]), [_PRESENT_BRANCH])
        self.assertEqual(list(fields["missing"]), [_ABSENT_BRANCH])
        first_inference = next(i for i, entry in enumerate(timeline) if entry[0] == "infer")
        self.assertLess(timeline.index(("event", "research.refs")), first_inference)

    def test_refs_log_agrees_with_prompt(self):
        """refs-log-matches-prompt: available and possibly-absent sets match the ref log."""
        self.assertIn("Only a branch the ref log marks fetched is available as origin/<branch>", _GATEWAY)
        self.assertIn('record("research.refs"', _RUNNER)
        self.assertIn("requested=refs_requested", _RUNNER)
        self.assertIn("fetched=list(refs)", _RUNNER)
        self.assertIn("missing=[name for name in refs_requested if name not in refs]", _RUNNER)
        events, _timeline, messages, snapshot_refs = self._run_research_dispatch()
        prompt = self._research_prompt(messages)
        fields = self._refs_event(events)
        available, possibly_absent = self._prompt_ref_sets(prompt, fields)
        self.assertEqual(snapshot_refs, [_PRESENT_BRANCH])
        self.assertEqual(available, set(snapshot_refs))
        self.assertEqual(possibly_absent, {_ABSENT_BRANCH})
        self.assertEqual(available, set(fields["fetched"]))
        self.assertEqual(possibly_absent, set(fields["missing"]))
        self.assertCountEqual(fields["requested"], [_PRESENT_BRANCH, _ABSENT_BRANCH])

    def test_absent_branch_is_not_promised_available(self):
        """absent-branch criterion: concrete absent ref gets verify wording, never availability."""
        self.assertIn("possibly-absent", _GATEWAY)
        self.assertIn("git rev-parse --verify --quiet origin/<branch>", _GATEWAY)
        self.assertIn("Only a branch the ref log marks fetched is available as origin/<branch>", _GATEWAY)
        self.assertIn('record("research.refs"', _RUNNER)
        events, _timeline, messages, _snapshot_refs = self._run_research_dispatch()
        prompt = self._research_prompt(messages)
        fields = self._refs_event(events)
        self.assertIn(_ABSENT_BRANCH, fields["missing"])
        self.assertNotIn(_ABSENT_BRANCH, fields["fetched"])
        self.assertIn("possibly-absent", prompt)
        self.assertIn("git rev-parse --verify --quiet origin/<branch>", prompt)
        self.assertNotIn("is available as origin/" + _ABSENT_BRANCH, prompt)

    def test_fetched_branch_is_advertised(self):
        """present-branch criterion: fetched ref keeps availability and concrete diff wording."""
        self.assertIn("Only a branch the ref log marks fetched is available as origin/<branch>", _GATEWAY)
        self.assertIn("git diff origin/<branch>", _GATEWAY)
        self.assertIn('record("research.refs"', _RUNNER)
        events, _timeline, messages, _snapshot_refs = self._run_research_dispatch()
        prompt = self._research_prompt(messages)
        fields = self._refs_event(events)
        available, possibly_absent = self._prompt_ref_sets(prompt, fields)
        self.assertIn(_PRESENT_BRANCH, available)
        self.assertIn("Only a branch the ref log marks fetched is available as origin/<branch>",
                      prompt)
        self.assertIn("git diff origin/<branch>", prompt)
        self.assertNotIn(_PRESENT_BRANCH, possibly_absent)
        self.assertNotIn(_PRESENT_BRANCH, fields["missing"])


class ResearchRefsCriterionSensors(unittest.TestCase):
    """Attribute each criterion failure to a registered guard case."""

    def _assert_criterion_green(self, case):
        env = dict(os.environ)
        env["PYTHONPATH"] = "src"
        completed = subprocess.run(
            [sys.executable, "-m", "unittest", case],
            cwd=_ROOT, env=env, capture_output=True, text=True, check=False)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    def test_refs_event_emitted_criterion_sensor(self):
        self._assert_criterion_green(
            "tests.sofa.test_research_branch_agreement.TestResearchBranchAgreement."
            "test_research_records_requested_and_fetched_refs")

    def test_refs_log_matches_prompt_criterion_sensor(self):
        self._assert_criterion_green(
            "tests.sofa.test_research_branch_agreement.TestResearchBranchAgreement."
            "test_refs_log_agrees_with_prompt")

    def test_possibly_absent_verify_criterion_sensor(self):
        self._assert_criterion_green(
            "tests.sofa.test_research_branch_agreement.TestResearchBranchAgreement."
            "test_possibly_absent_branch_has_verify_instruction")

    def test_absent_branch_not_promised_criterion_sensor(self):
        self._assert_criterion_green(
            "tests.sofa.test_research_branch_agreement.TestResearchBranchAgreement."
            "test_absent_branch_is_not_promised_available")

    def test_fetched_branch_advertised_criterion_sensor(self):
        self._assert_criterion_green(
            "tests.sofa.test_research_branch_agreement.TestResearchBranchAgreement."
            "test_fetched_branch_is_advertised")
