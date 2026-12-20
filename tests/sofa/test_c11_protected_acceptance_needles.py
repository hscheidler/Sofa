'''Collected unit sensor for criterion C11: the protected acceptance files stay intact.

C11 pins the whole-change diff property: the acceptance tests that live in
tests/sofa/test_controller_concurrency.py, test_controller_slot.py,
test_controller_deferrals.py and test_promote.py are added by this change and
must not be modified, deleted or renamed. The checklist artifact (git diff vs
78a8565) is read by verify-done; the collected suite carried no case for the
property (tests/sofa/test_c11_protected_acceptance_untouched.py contributes
no case to the unfiltered discovery), so this module pins the layer the
configured command does run: every protected file exists and still holds its
named acceptance holder and case. Deleting, renaming or gutting a protected
case fails here; a same-name line edit stays with the runner integrity
boundary (sensors-touched routes the edit back to protect-tests), pinned by
tests.sofa.test_implement.IntegrityTests.
'''

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

PROTECTED_ACCEPTANCE = (
    ('tests/sofa/test_controller_concurrency.py',
     'class ClassifierSlotTests(unittest.TestCase)',
     'def test_no_classification_running_means_none_in_flight(self)'),
    ('tests/sofa/test_controller_slot.py',
     'class SlotHoldTests(unittest.TestCase)',
     'def test_a_refusal_backs_off_and_is_not_persisted(self)'),
    ('tests/sofa/test_controller_deferrals.py',
     'class DeferralCapTests(unittest.TestCase)',
     'def test_a_deferral_never_holds_and_replaces_its_label(self)'),
    ('tests/sofa/test_promote.py',
     'class MergeConflictTests(unittest.TestCase)',
     'def test_conflict_is_recorded_as_machine_readable_outcome(self)'),
)


class ProtectedAcceptanceNeedles(unittest.TestCase):
    '''C11: each protected acceptance file keeps its holder and its named case.'''

    def test_every_protected_acceptance_file_still_holds_its_named_case(self):
        for relative, holder, named_case in PROTECTED_ACCEPTANCE:
            with self.subTest(file=relative):
                text = (ROOT / relative).read_text(encoding='utf-8')
                self.assertIn(holder, text, relative + ' lost its acceptance holder')
                self.assertIn(named_case, text, relative + ' lost its named acceptance case')


if __name__ == '__main__':
    unittest.main()
