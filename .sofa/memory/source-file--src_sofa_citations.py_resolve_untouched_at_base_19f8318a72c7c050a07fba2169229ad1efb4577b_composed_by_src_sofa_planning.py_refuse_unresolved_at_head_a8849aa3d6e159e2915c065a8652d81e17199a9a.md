---
schema: 1
key: source-file--src_sofa_citations.py_resolve_untouched_at_base_19f8318a72c7c050a07fba2169229ad1efb4577b_composed_by_src_sofa_planning.py_refuse_unresolved_at_head_a8849aa3d6e159e2915c065a8652d81e17199a9a
created: '2026-12-17T07:13:53Z'
expires: null
status: active
source:
- sofa-149376b75bc2f7eb9c27fd8a39b1671c
links: []
supersedes: []
---

{"created": "2026-12-17T07:13:53Z", "evidence": "citations.py is absent from the change diff (recorded invariant 'citations.py untouched'), so the behavior is inherited, not introduced; the shipped regression cases tests.sofa.test_citation_resolution.ReadFailureCase.test_read_failure_degrades_to_skip and tests.sofa.test_citation_resolution.UnparseableSourceCase.test_pathological_source_is_a_skip_not_a_raise are in the collected inventory at head a8849aa3 and the full suite is green 1131/1131 exit 0, so the skip behavior holds at head.", "expected": "The gate surfaces a diagnostic that the citation could not be checked (skip made visible), or refuses the citation, so no unchecked citation reaches the gate as if checked.", "id": "resolver-skip-silent", "location": "src/sofa/citations.py resolve (untouched at base 19f8318a72c7c050a07fba2169229ad1efb4577b); composed by src/sofa/planning.py refuse_unresolved at head a8849aa3d6e159e2915c065a8652d81e17199a9a", "observed": "resolve degrades read failure and unparseable source to a silent skip (returns empty), so refuse_unresolved passes the citation without any diagnostic — the gate is best-effort, not absolute, exactly at the boundary where it cannot vouch.", "path": "src/sofa/citations.py resolve (untouched at base 19f8318a72c7c050a07fba2169229ad1efb4577b); composed by src/sofa/planning.py refuse_unresolved at head a8849aa3d6e159e2915c065a8652d81e17199a9a", "revision": "19f8318a72c7c050a07fba2169229ad1efb4577b", "scenario": "A define-done design or plan-tasks task cites a path that exists at the base snapshot but whose content cannot be read or parsed from the snapshot (permission failure or pathological source); checked_output runs the citation gate on the answer.", "severity": "minor", "source": "sofa-149376b75bc2f7eb9c27fd8a39b1671c"}
