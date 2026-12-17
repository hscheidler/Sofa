---
schema: 1
key: source-file--config_process_process.sofa.yaml_project_checks.sofa_tests_sofa_delivery_conformance.py
created: '2026-12-17T15:08:37Z'
expires: null
status: active
source:
- sofa-94bc57d81a86febe9a31d5be6e4e8238
links: []
supersedes: []
---

{"created": "2026-12-17T15:08:37Z", "evidence": "verify-done coverage.not_reached names the conformance-sandbox fixtures as not configured in project checks; the c4 guard evidence states the conformance assertions are not unit-collected and pinned as executed file text; the two runner-executed commands (unit discovery, lint) cannot collect the fixture.", "expected": "The conformance-sandbox assertions that form the end-to-end leg of criterion c4-artifacts-carry-head execute green as part of the configured check plan at every candidate head.", "id": "c4-end-to-end-leg-not-executed", "location": "config/process/process.sofa.yaml project_checks.sofa; tests/sofa/delivery_conformance.py:124-183", "observed": "delivery_conformance.py is not unit-collected and no conformance-sandbox check is configured in project checks, so the runner executed no record of these assertions at the candidate head. Their existence is pinned as file text by ConformanceNeedlesPin, and their behavior is covered only indirectly by the executed unit helper guard plus its mutation proof; text presence proves the assertions exist, not that they pass.", "path": "config/process/process.sofa.yaml project_checks.sofa; tests/sofa/delivery_conformance.py", "revision": "0498a627b250c0b627c661e29dc029f45e6ee5b8", "scenario": "A reviewer or rework round wants the C4 end-to-end acceptance assertions run at a candidate head: after a rejecting review each open_findings entry carries the rejected head, each proof carries the protection base, and the rework context previous_findings entries carry the rejected head.", "severity": "minor", "source": "sofa-94bc57d81a86febe9a31d5be6e4e8238"}
