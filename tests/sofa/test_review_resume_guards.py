'''Registered unit guards for the review kill-and-resume change.

tests/sofa/delivery_conformance.py sits outside the test_*.py discovery pattern, so its
ReviewResumeAfterKill case is a conformance sandbox, not a registered unit sensor. These
guards pin the same promises at unit level: one case per done criterion that no
inventory case carries.
'''

import json
import unittest
from pathlib import Path

from sofa.delivery import Delivery


class SettledLedger:
    '''Ledger stand-in: the delivery-key lookup finds one settled run; new admits recorded.'''

    def __init__(self, run, output):
        self.run = run
        self.output = output
        self.admitted = []

    def transaction(self):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def execute(self, *args, **kwargs):
        return self

    def fetchone(self):
        return (self.run,)

    def admit(self, pins):
        self.admitted.append(pins[0])
        return 'fresh-run'

    def get(self, run):
        if run != self.run:
            raise KeyError(run)
        return {'state': 'done', 'output': self.output}


class SettledPerspectiveReuse(unittest.TestCase):
    '''resume-partial: a perspective whose delivery run already settled (publishing/done) is
    reused from the ledger on relaunch, without re-admitting the run or re-invoking transport.'''

    def test_a_settled_delivery_run_is_reused_without_reinvoking_transport(self):
        verdict = {'verdict': 'LGTM', 'change_risk': 'low', 'evidence': 'settled perspective',
                   'findings': []}
        ledger = SettledLedger('settled-run', json.dumps(verdict))
        route = {'provider': 'strata', 'model': 'local', 'max_output_tokens': 16}
        bundles = {'adversarial-review': {'prompt': 'prompt',
                                          'perspectives': {'review-behavior': 'brief'},
                                          'tokens': 16, 'iterations': 1,
                                          'skill_version': 1, 'routes': [route],
                                          'timeout': 1}}

        def transport(**kw):
            raise AssertionError('transport re-invoked for a settled perspective')

        def select_route(step, reviewer):
            return route

        worker = Delivery.for_task(Path('.').resolve(), ledger, object(), bundles,
                                   ports={'gateway': object(), 'traces': object(),
                                          'transport': transport,
                                          'select_route': select_route})
        worker.version = 'fixture-version'
        task = {'id': 'sofa-guard-item',
                'metadata': {'sofa': {'parent': 'sofa-guard-parent',
                                      'delivery': {'base': 'b' * 40, 'head': 'h' * 40,
                                                   'round': 1}}}}
        self.assertEqual(worker.model('adversarial-review', task, {'criteria': ['resume-partial']},
                                      perspective='review-behavior'), (verdict, 'settled-run'))
        self.assertEqual(ledger.admitted, [])


class ReviewFixtureSignalGuard(unittest.TestCase):
    '''no-devcontainer-signal: the fixture raises SIGSTOP and SIGKILL only against the forked
    child, never against the devcontainer process that runs the suite.'''

    def test_the_review_resume_fixture_signals_only_the_forked_child(self):
        source = Path('tests/sofa/delivery_conformance.py').read_text()
        stops = [line.strip() for line in source.splitlines() if 'signal.SIGSTOP' in line]
        kills = [line.strip() for line in source.splitlines() if 'signal.SIGKILL' in line]
        self.assertEqual(stops, ['os.kill(os.getpid(), signal.SIGSTOP)'])
        self.assertEqual(kills, ['os.kill(pid, signal.SIGKILL)'])
        self.assertLess(source.index('pid = os.fork()'), source.index('def stop_here():'))


class ExistingDeliverySuiteStands(unittest.TestCase):
    '''regression-existing-delivery: the existing delivery unit module keeps passing unchanged.'''

    def test_the_existing_delivery_unit_module_still_passes(self):
        result = unittest.TestResult()
        unittest.TestLoader().loadTestsFromName('tests.sofa.test_delivery').run(result)
        self.assertEqual(result.errors, [])
        self.assertEqual(result.failures, [])
        self.assertGreaterEqual(result.testsRun, 7)
