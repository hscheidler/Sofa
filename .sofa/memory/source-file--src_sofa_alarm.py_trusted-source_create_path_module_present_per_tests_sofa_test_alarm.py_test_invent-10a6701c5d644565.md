---
schema: 1
key: source-file--src_sofa_alarm.py_trusted-source_create_path_module_present_per_tests_sofa_test_alarm.py_test_invent-10a6701c5d644565
created: '2026-12-23T10:54:20Z'
expires: null
status: active
source:
- sofa-a008d1622829b869b617b31f3ebc8e14
links: []
supersedes: []
---

{"created": "2026-12-23T10:54:20Z", "evidence": "previous_findings['alarm-create-path-not-using-stored-digest']; implementer_responses['1e4d74e8c3e5e0d12d592b95bd529f96306d9e34452b0a8a5209f5ce922b9c32']; test_inventory contains tests.sofa.test_alarm.TrustedSourceHealingTest.test_re_raise_heals_a_torn_source_digest and tests.sofa.test_alarm.TrustedSourceTest.test_alarm_issue_is_trusted_internal_source; guard_proofs cover only C1, C2, C3 and C7; runner unit-tests exit 0 (1149/1149); the diff touches only src/sofa/project.py and tests/sofa/test_project_file.py.", "expected": "If alarm.py is present, its trusted-source create path computes metadata.sofa.source.entry_sha256 with stored_digest(description) before the single store.create (or delegates to project.file_issue), so the digest is correct from the first write and no corrective update is needed.", "id": "alarm-create-path-not-using-stored-digest", "location": "src/sofa/alarm.py trusted-source create path (module present per tests/sofa/test_alarm.py test inventory; source not supplied)", "observed": "The supplied diff changes only src/sofa/project.py (adds stored_digest and the one-write digest in file_issue) and tests/sofa/test_project_file.py. The alarm tests run in the full suite (1149/1149, exit 0), but src/sofa/alarm.py is not in the supplied sources, so its create path cannot be inspected. The implementer response says alarm.py is absent from the supplied workspace sources and that no exact edit can be constructed without inventing file content.", "path": "src/sofa/alarm.py trusted-source create path (module present per tests/sofa/test_alarm.py test inventory; source not supplied)", "revision": "e2f6e40e086dde292b22c4f54c6497f5bda038b3", "scenario": "The alarm feature is present in the tree (tests.sofa.test_alarm.* in the test inventory), but src/sofa/alarm.py is not modified by this change and is not included in the supplied sources. If an alarm issue create is interrupted after the create write and before any post-create digest repair, the persisted metadata.sofa.source.entry_sha256 could differ from the stored body.", "severity": "major", "source": "sofa-a008d1622829b869b617b31f3ebc8e14"}
