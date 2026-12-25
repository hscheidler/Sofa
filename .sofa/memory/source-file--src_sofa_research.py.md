---
schema: 1
key: source-file--src_sofa_research.py
created: '2026-12-23T08:15:59Z'
expires: null
status: active
source:
- sofa-4c95662eac74fcd2f3d36dee71c6c54b
links: []
supersedes: []
---

{"created": "2026-12-23T08:15:59Z", "evidence": "tests/sofa/test_check_sandbox_docstring_contract.py checks only `for token in (\"returncode\", \"timeout\", \"oserror\", \"refused\", \"step\"): self.assertIn(token, text, ...)` on `inspect.getdoc(research.check_sandbox)`. tests/sofa/test_check_sandbox_boundary_guards.py uses `mock.patch.object(project_planner, \"check_sandbox\", side_effect=diwan.Refused(...))`. No other check_sandbox case appears in the supplied test_inventory.", "expected": "For a contract recorded as load-bearing behavior, each failure mode would have a focused test that stubs subprocess.run and calls the real check_sandbox, asserting diwan.Refused and the failed-step name.", "id": "check-sandbox-failure-contract-has-no-behavioral-test", "location": "src/sofa/research.py:check_sandbox; tests/sofa/test_check_sandbox_docstring_contract.py; tests/sofa/test_check_sandbox_boundary_guards.py", "observed": "The docstring test only token-matches the docstring text; the boundary test patches check_sandbox itself with a pre-built diwan.Refused. The full suite result therefore does not evidence the recorded runtime conversion behavior.", "path": "src/sofa/research.py", "revision": "bfae9e542c9ca662192c5260a26327c8c43514ee", "scenario": "The new docstring records a failure contract: a nonzero probe returncode, a probe timeout and a spawn OSError must each surface as diwan.Refused naming the failed step. No test exercises the real check_sandbox for any of these three modes.", "severity": "minor", "source": "sofa-4c95662eac74fcd2f3d36dee71c6c54b"}
