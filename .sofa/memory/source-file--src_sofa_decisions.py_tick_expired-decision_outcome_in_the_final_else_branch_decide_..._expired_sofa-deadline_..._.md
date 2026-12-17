---
schema: 1
key: source-file--src_sofa_decisions.py_tick_expired-decision_outcome_in_the_final_else_branch_decide_..._expired_sofa-deadline_..._
created: '2026-12-17T07:10:47Z'
expires: null
status: active
source:
- sofa-ca3aeca83227b1655c6df5fdc20da9ae
links: []
supersedes: []
---

{"created": "2026-12-17T07:10:47Z", "evidence": "test_inventory at c5f15789 lists no expiry-outcome case in tests.sofa.test_decisions; guard proof C7 shows the branch fires only under the 'elif True or now >= ...' mutation; the supplied diff carries the base expiry body verbatim into the else branch.", "expected": "A head check executes the expired outcome through the refactored ladder, so a routing or argument regression introduced by the relocation cannot ship green.", "id": "tick-expired-outcome-unexecuted", "location": "src/sofa/decisions.py tick, expired-decision outcome in the final else branch (decide(..., 'expired', 'sofa-deadline', ...))", "observed": "No case in the supplied head inventory executes the expired outcome on head: the C7 guard reaches that call only under mutation and otherwise asserts the non-overdue side, and the base suite (911 cases) had no expiry tick test either, so the relocation preserved the body but left it without an executing check.", "path": "src/sofa/decisions.py tick, expired-decision outcome in the final else branch (decide(..., 'expired', 'sofa-deadline', ...))", "revision": "eeb6eee6332c0cd75dbc92d6787dee06108ee572", "scenario": "A waiter's waiting decision passes its deadline with no escalate_to: tick decides it expired, closes the native gate and drops the label.", "severity": "minor", "source": "sofa-ca3aeca83227b1655c6df5fdc20da9ae"}
