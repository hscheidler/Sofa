---
schema: 1
key: source-file--src_sofa_runner.py
created: '2026-12-20T22:19:26Z'
expires: null
status: active
source:
- sofa-52ee7b71805f02da6c98c3e01dc27f40
links: []
supersedes: []
---

{"created": "2026-12-20T22:19:26Z", "evidence": "Head diff of src/sofa/runner.py reshapes only the function head; tests/sofa/test_runner_dispatch_request.py pins the request surface only; bound run (tests.sofa.test_runner_tree_wiring + tests.sofa.test_runner + tests.sofa.test_runner_dispatch_request) 131/131 exit 0 includes the carried-branch guards; full suite 2449/2449 exit 0.", "expected": "Criterion c1 prose promises separate phases (validate/select, claim, admit, provision workspace, build context) with narrow collaborators.", "id": "dispatch-phase-methods-not-extracted", "location": "src/sofa/runner.py:dispatch (coordinator body after the DispatchRequest.validate call)", "observed": "Head delivers the typed DispatchRequest, the verbatim up-front checks in validate(), and a 7-parameter dispatch signature, but claim/admit/provision/build-context preconditions stay inside the dispatch body; the in-code comment cites a source-level guard pinning carried-branch wiring inside dispatch, which the inventory backs only at behavior level (tests.sofa.test_runner.DispatchCarriedRefGuard.test_dispatch_wires_the_carried_helper_into_referenced_branches).", "path": "src/sofa/runner.py", "revision": "bfae9e542c9ca662192c5260a26327c8c43514ee", "scenario": "A maintainer changes a claim, admit, provision-workspace, or build-context precondition in the coordinator: those phase preconditions remain interleaved in one long body next to validation, so a single-phase edit still requires reading and re-reasoning the entire coordinator.", "severity": "minor", "source": "sofa-52ee7b71805f02da6c98c3e01dc27f40"}
