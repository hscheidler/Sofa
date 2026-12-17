---
schema: 1
key: source-file--src_sofa_controller.py
created: '2026-12-17T14:11:55Z'
expires: null
status: active
source:
- sofa-b1975a3a75a4ef06807cf8543f79653e
links: []
supersedes: []
---

{"created": "2026-12-17T14:11:55Z", "evidence": "Base and head sources read; the base comment block at controller.py:186-193 documents the except Exception (1, 1) behavior explicitly. Not triggered by any diff hunk.", "expected": "A resolution failure should be visible (named refusal or log) rather than silently sizing every worker at (1, 1); the base comment in this very function calls the silent default 'the silent-default class this change removes'.", "id": "concurrency-limits-silent-cap-swallow", "location": "src/sofa/controller.py:198-214 (concurrency_limits try/except returning (1, 1))", "observed": "The swallow stands in head f4353644. This change did not introduce it (base had the same except) and its comments acknowledge the class while leaving the site untouched, so it is filed as its own work item and does not hold this pull request.", "path": "src/sofa/controller.py", "revision": "5aa34ba7d3e303bcf9ef862ad0b1dd8abc1fb59b", "scenario": "A shipped project whose profile resolution fails inside concurrency_limits for any reason (unreadable workflow, load_profile refusal, the named ValueError itself) — the except Exception returns per-project and classifier caps of (1, 1) with no log.", "severity": "minor", "source": "sofa-b1975a3a75a4ef06807cf8543f79653e"}
