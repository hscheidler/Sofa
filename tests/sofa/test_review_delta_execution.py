"""Registered guards for the review-delta promises.

The former wrapper drove the compiled conformance rework scenario from the
discovered suite. The scenario reads a runner-staged fixture.json that does
not exist in the unit-suite working directory, so the wrapper was red on
every run instead of guarding. c2 and c3 stay pinned by the registered
source-pin cases in tests/sofa/test_review_delta_guards.py, which the runner
proves differentially. This module keeps those pins collected and green, and
ReworkReviewContextFlow drives the real rework round in-process so the runtime
promises are executed, not only inspected.
"""

import inspect
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import sofa.delivery as delivery_module
from sofa.delivery import Delivery
from tests.sofa.test_review_delta_guards import ReworkDeltaSources


class ReworkDeltaSourcePinsStand(unittest.TestCase):
    """The registered source pins for the review-delta promises collect and stay green."""

    def test_the_review_delta_source_pins_collect_and_run_green(self):
        result = unittest.TestResult()
        unittest.TestLoader().loadTestsFromTestCase(ReworkDeltaSources).run(result)
        self.assertEqual(result.testsRun, 3)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.failures, [])


class DeltaRangeExcludesUnchangedFiles(unittest.TestCase):
    """c2/c5: the executed git range, not only the source text.

    The conformance scenario needs a runner-staged fixture.json, so it cannot run in
    the unit suite. This case runs the same git call the review branch runs, on a real
    repository: a file untouched since the reviewed head must be absent from the delta
    and present in the cumulative base..head diff the delta is added beside.
    """

    def test_a_byte_identical_file_is_absent_from_the_delta_and_present_in_the_cumulative_diff(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)

            def run(*args):
                return subprocess.check_output(["git", "-C", str(repo), *args]).decode()

            def diff(*revisions):
                return run("diff", "--no-ext-diff", *revisions)

            run("init", "-q")
            run("config", "user.name", "Guard")
            run("config", "user.email", "guard@localhost")
            (repo / "value.h").write_text("inline int value(){return 0;}\n")
            run("add", "-A")
            run("commit", "-qm", "base")
            base = run("rev-parse", "HEAD").strip()
            (repo / "value.h").write_text("inline int value(){return 1;}\n")
            run("commit", "-qam", "reviewed correction")
            reviewed = run("rev-parse", "HEAD").strip()
            (repo / "test").mkdir()
            (repo / "test" / "extra.cpp").write_text("int guard = 1;\n")
            run("add", "-A")
            run("commit", "-qm", "later correction")
            head = run("rev-parse", "HEAD").strip()

            self.assertNotEqual(reviewed, head)
            delta = diff(reviewed, head)
            cumulative = diff(base, head)
            self.assertTrue(delta.startswith("diff --git "))
            self.assertIn("test/extra.cpp", delta)
            self.assertNotIn("a/value.h b/value.h", delta)
            self.assertIn("value.h", cumulative)


class DeltaIsBuiltFromThePriorReviewedHead(unittest.TestCase):
    """c2/c3/c5 wiring: prior head resolution, the delta call, the cumulative diff key kept."""

    def test_the_review_context_builds_the_delta_from_the_prior_head_and_keeps_the_diff(self):
        source = inspect.getsource(Delivery._advance)
        self.assertIn('context["previous_reviewed_head"] = prior or None', source)
        self.assertIn('context["delta"] = git(tree, "diff", "--no-ext-diff", prior, head)', source)
        # The cumulative diff key survives; it is the numbered render of base..head, not a bare build.
        self.assertIn('render_diff(tree, d["base"], head', source)
        self.assertIn("diff=diff)", source)
        self.assertNotIn('git(tree, "diff", "--no-ext-diff", d["base"], head)', source)


class ReworkReviewContextFlow(unittest.TestCase):
    '''c2/c3/c5 and the failure path, executed: drive Delivery._advance through a rework round.'''

    def test_a_rework_review_names_the_rejected_head_and_an_unreachable_prior_degrades(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp) / 'repo'
            repo.mkdir()

            def run(*args):
                return subprocess.check_output(['git', '-C', str(repo), *args], text=True).strip()

            run('init', '-q')
            run('config', 'user.name', 'Guard')
            run('config', 'user.email', 'guard@localhost')
            (repo / 'value.h').write_text('inline int value(){return 0;}')
            run('add', '-A')
            run('commit', '-qm', 'base')
            base = run('rev-parse', 'HEAD')
            (repo / 'value.h').write_text('inline int value(){return 1;}')
            run('commit', '-qam', 'reviewed correction')
            reviewed = run('rev-parse', 'HEAD')
            (repo / 'test').mkdir()
            (repo / 'test' / 'extra.cpp').write_text('int guard = 1;')
            run('add', '-A')
            run('commit', '-qm', 'later correction')
            head = run('rev-parse', 'HEAD')
            self.assertNotEqual(reviewed, head)

            task = {'id': 'sofa-flow', 'status': 'in_progress', 'assignee': 'sofa-delivery',
                    'labels': [], 'description': 'rework delta flow',
                    'metadata': {'sofa': {
                        'next_step': 'adversarial-review', 'done_criteria': [], 'assessment': {},
                        'parent': 'sofa-parent', 'touchpoints': [], 'required_links': [],
                        'delivery': {'base': base, 'head': reviewed, 'round': 0, 'history': [],
                                     'perspectives': ['review-behavior'], 'reviewers': 1, 'gate': False,
                                     'workspace': repo.name, 'verification': {}, 'precheck': {},
                                     'open_findings': {}}}}}
            m = task['metadata']['sofa']
            d = m['delivery']
            d['inputs'] = delivery_module.digest(
                [m['done_criteria'], m['assessment'], m['parent'], m['touchpoints']])
            d['version'] = 'flow-version'

            class Store:
                def issue(self, iid):
                    return task

                def close(self, *args):
                    pass

            class Ledger:
                def transaction(self):
                    return self

                def __enter__(self):
                    return self

                def __exit__(self, *exc):
                    return False

                def check_holds(self, db):
                    pass

                def active_event(self, db):
                    return None

                def execute(self, *args):
                    return self

                def fetchone(self):
                    return (0,)

            contexts = []
            finding = dict(attribution='introduced', location='value.h:1', scenario='positive value',
                           expected='additional guard', observed='test missing', evidence='diff',
                           impact='none-observed', likelihood='once', severity='minor',
                           disposition='fix', owner='sofa-flow', fix='add coverage',
                           **{'source-trust': 'confirmed-in-code',
                              'evidence-strength': 'static-reasoning'})
            worker = delivery_module.Delivery.__new__(delivery_module.Delivery)
            worker.state = repo.parent
            worker.store = Store()
            worker.ledger = Ledger()
            worker.actor = 'sofa-delivery'
            worker.version = 'flow-version'
            worker.bundles = {'adversarial-review': {'tokens': 16}}
            worker.rules = {'approval_paths': [], 'approval_lines': None}
            worker.capacity = lambda: None

            def model(step, task_, context, **kw):
                contexts.append(dict(context))
                index = len(contexts)
                if index == 1:
                    return (dict(verdict='reject', change_risk='medium', evidence='missing guard',
                                 findings=[finding]), 'run-1')
                return (dict(verdict='LGTM', change_risk='medium', evidence='checked rework',
                             findings=[]), 'run-%d' % index)

            def correct(task_, step, reason):
                dd = task_['metadata']['sofa']['delivery']
                dd['history'].append(dict(step=step, head=dd['head'], round=dd['round'],
                                          reason=reason))
                dd.pop('review', None)
                dd['head'] = head
                dd['round'] += 1
                task_['metadata']['sofa']['next_step'] = 'implement'

            worker.model = model
            worker.correct = correct
            with patch.multiple(
                    delivery_module,
                    workspace=lambda state, iid: repo,
                    clean=lambda tree, rev: None,
                    files_at=lambda tree, rev: {},
                    criteria=lambda done: {},
                    persist=lambda *a, **k: None,
                    cursor_labels=lambda task_: set()):
                self.assertEqual(worker._advance(task['id'], None), 'implement')
                self.assertEqual(contexts[0]['previous_reviewed_head'], None)
                self.assertNotIn('delta', contexts[0])
                self.assertNotIn('delta_unavailable', contexts[0])
                self.assertEqual(contexts[0]['diff'], delivery_module.render_diff(
                    repo, base, reviewed, context=delivery_module.DIFF_CONTEXT_LINES,
                    limit=delivery_module.DIFF_CHAR_LIMIT))
                m['next_step'] = 'adversarial-review'
                self.assertEqual(worker._advance(task['id'], None), 'merge')
                self.assertEqual(contexts[1]['previous_reviewed_head'], reviewed)
                self.assertEqual(contexts[1]['delta'], delivery_module.git(
                    repo, 'diff', '--no-ext-diff', reviewed, head))
                self.assertIn('test/extra.cpp', contexts[1]['delta'])
                self.assertNotIn('a/value.h b/value.h', contexts[1]['delta'])
                self.assertIn('value.h', contexts[1]['diff'])
                self.assertTrue(contexts[1]['previous'])
                self.assertIn('previous_findings', contexts[1])
                d['review'] = {'head': 'f' * 40}
                m['next_step'] = 'adversarial-review'
                self.assertEqual(worker._advance(task['id'], None), 'merge')
                self.assertEqual(contexts[2]['previous_reviewed_head'], 'f' * 40)
                self.assertNotIn('delta', contexts[2])
                self.assertIn('delta_unavailable', contexts[2])
                self.assertIn('missing', contexts[2]['delta_unavailable'])
                self.assertIn('value.h', contexts[2]['diff'])
                # An unmoved head (retry or resume re-enters review without a correction) must omit the delta
                # key entirely: a head..head diff is an empty string, and an empty delta claims a correction
                # that never happened. Deleting the 'prior != head' clause fails this executed assertion.
                d['review'] = {'head': d['head']}
                m['next_step'] = 'adversarial-review'
                self.assertEqual(worker._advance(task['id'], None), 'merge')
                self.assertEqual(contexts[3]['previous_reviewed_head'], d['head'])
                self.assertNotIn('delta', contexts[3])
                self.assertNotIn('delta_unavailable', contexts[3])
                self.assertIn('value.h', contexts[3]['diff'])
