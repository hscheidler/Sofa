---
schema: 1
key: source-file--tests_sofa_planning_conformance.py
created: '2026-12-17T23:07:49Z'
expires: null
status: active
source:
- sofa-a94a89f3e4f69805b525b3c203dc5ebc
links: []
supersedes: []
---

{"created": "2026-12-17T23:07:49Z", "evidence": "Executed checks list in the verification inputs (ruff, mypy, unittest discover -p 'test_*.py', 2044/2044); verifier not_verified entry naming the declared check and its reason; guard_proofs record for AccountingTests.test_dispatch_completes_a_separate_defects_answer_but_still_checks_a_planning_answer (criterion c5, method mutation, proof pass).", "expected": "A declared executable criterion's artifact is exercised by at least one configured check, or its assertions live in a test_*.py-collected module.", "id": "conformance-module-outside-suite-discovery", "location": "tests/sofa/planning_conformance.py:85 vs suite discovery pattern test_*.py (configured checks: lint, types, unit-tests only)", "observed": "The module does not match the discovery pattern and no standalone run was supplied; the verifier disclosed the gap in not_verified and scored c5 pass on the guard's executed mutation proof plus inventory presence plus the green unfiltered suite.", "path": "tests/sofa/planning_conformance.py", "revision": "dfa52c4f1495837830a2de58022ec459909559af", "scenario": "A verifier or operator runs only the configured checks; criterion c5's declared command 'PYTHONPATH=src python -m unittest tests.sofa.planning_conformance' executes nowhere automatic, so the conformance module's dispatch-on-separate-defects-and-planning assertions are exercised by no automatic check on future rounds.", "severity": "minor", "source": "sofa-a94a89f3e4f69805b525b3c203dc5ebc"}
