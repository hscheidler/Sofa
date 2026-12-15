---
schema: 1
id: sofa-5mgj5tl5qeelwto3
title: 'File as its own item (not part of this pull request): regenerate the inventory…'
type: chore
created: '2026-12-14T09:01:01Z'
author: sofa
source: null
external_ref: sofa:review-finding:a9df7d761cae3e7c7e096c3626da2cd883a701ea7fbf788cf2cf8081b8d68ae4
links:
- type: discovered-from
  target: sofa-aef5beedd199f6352b435363a36b5735
- type: duplicates
  target: sofa-5r2ergzivpubhjc6
attachments: []
---

Independently found by the review of sofa-aef5beedd199f6352b435363a36b5735 (pull request #133) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner-supplied test inventory for task sofa-aef5beedd199f6352b435363a36b5735 (e.g. unittest.loader._FailedTest.tests.ottoman.test_store, unittest.loader._FailedTest.tests.sofa.test_alarm, unittest.loader._FailedTest.tests.sofa.test_runner); not in the diff
scenario: A later reader treats the runner-supplied test inventory as the manifest of the executed suite when auditing guard coverage or delta counts.
expected: The inventory lists the same cases the executed unfiltered check collected and passed (734/734, exit 0) and contains no placeholder loader-failure cases.
observed: The inventory carries 53 unittest.loader._FailedTest.* entries (e.g. tests.sofa.test_alarm, tests.sofa.test_runner, tests.ottoman.test_store) while the executed run is green; a _FailedTest case cannot run green, so the manifest does not match the run it is supplied with. The new guard case is correctly listed as a real collected case. Not caused by this change (diff is two doc cells plus one new test file).
evidence: test_inventory in the supplied input lists the _FailedTest entries; checks[].name=unit-tests reports {passed:734,total:734}, exit 0; guard_proofs references the real inventory entry tests.sofa.test_scope_check_binding_guard.ScopeCheckBindingGuard.test_c8_both_docs_name_scope_check_for_the_scope_step.
suggested fix: File as its own item (not part of this pull request): regenerate the inventory in the same environment as the check run and diff it against the collected cases; if the 53 _FailedTest entries are a capture artifact, drop them from the manifest, otherwise repair the unimportable test modules.
