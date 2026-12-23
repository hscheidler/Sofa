---
schema: 1
key: source-file--tests_sofa_test_dashboard_sensor_retarget_guard.py
created: '2026-12-20T02:26:15Z'
expires: null
status: active
source:
- sofa-c0e294d738e68aef636f3bc4250ce962
links: []
supersedes: []
---

{"created": "2026-12-20T02:26:15Z", "evidence": "Runner-executed full-suite stderr at head 8ec83c58 recorded in the supplied verification handover: suite stderr warnings (SyntaxWarning tests/sofa/test_dashboard_sensor_retarget_guard.py:22-24, plus ResourceWarnings via unittest mock/sqlite) live in files this diff never touched. The module body was not read in this review; ruff does not flag it because the pinned rule set covers F401/F821/syntax errors only.", "expected": "A discovered test module compiles warning-free so recurring suite stderr stays clean and real diagnostics stand out.", "id": "preexisting-syntaxwarning-dashboard-sensor-retarget-guard", "location": "tests/sofa/test_dashboard_sensor_retarget_guard.py:22-24 (line hint from suite stderr; locate by the warning text emitted before the first case)", "observed": "A SyntaxWarning is printed from tests/sofa/test_dashboard_sensor_retarget_guard.py around lines 22-24 on every suite run; the typical cause is an invalid escape sequence in a non-raw string literal in the module body.", "path": "tests/sofa/test_dashboard_sensor_retarget_guard.py", "revision": "365722a1a8163ca37727a2bd5c70d88bb2336b9f", "scenario": "Run the pinned full unit suite (PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'); the interpreter emits a SyntaxWarning from this module on every run, before any case executes.", "severity": "minor", "source": "sofa-c0e294d738e68aef636f3bc4250ce962"}
