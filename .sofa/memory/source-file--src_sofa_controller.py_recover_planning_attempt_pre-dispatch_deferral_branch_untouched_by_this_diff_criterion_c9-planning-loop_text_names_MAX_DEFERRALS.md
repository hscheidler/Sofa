---
schema: 1
key: source-file--src_sofa_controller.py_recover_planning_attempt_pre-dispatch_deferral_branch_untouched_by_this_diff_criterion_c9-planning-loop_text_names_MAX_DEFERRALS
created: '2026-12-17T10:07:29Z'
expires: null
status: active
source:
- sofa-312847e32ce2f7e590bc03c8071bd684
links: []
supersedes: []
---

{"created": "2026-12-17T10:07:29Z", "evidence": "Guard record evidence field for c9-planning-loop ('MAX_DEFERRALS bound listed as unprotected sliver in evidence'); verifier integrity note sensors-intact with the sliver carried in its handover; the diff leaves the deferral branch region untouched; head suite 1640/1640 green with both existing deferral cases collected.", "expected": "The cap bound is held by an executing check the same way the deferral no-retry half is.", "id": "deferral-cap-bound-unguarded", "location": "src/sofa/controller.py recover_planning_attempt pre-dispatch deferral branch (untouched by this diff); criterion c9-planning-loop text names MAX_DEFERRALS", "observed": "The guard record for c9-planning-loop declares the bound an unprotected sliver: the no-retry half is protected by AccountingTests.test_transient_429_defers_without_charging_a_retry and AccountingTests.test_defer_branch_keeps_a_transient_refusal_off_the_retry_counter, but no supplied case pins the cap count itself. The symbol MAX_DEFERRALS does not appear in the supplied controller region, which defines MAX_ATTEMPTS (src/sofa/controller.py:29), so the criterion name may have drifted.", "path": "src/sofa/controller.py recover_planning_attempt pre-dispatch deferral branch (untouched by this diff); criterion c9-planning-loop text names MAX_DEFERRALS", "revision": "b9cc6acd636b01dddb7390e9c059a95198d18677", "scenario": "A future regression to the deferral cap bound or its label handling silently breaks the criterion's promised MAX_DEFERRALS semantics and no registered case reds.", "severity": "minor", "source": "sofa-312847e32ce2f7e590bc03c8071bd684"}
