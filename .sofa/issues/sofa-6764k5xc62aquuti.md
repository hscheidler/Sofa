---
schema: 1
id: sofa-6764k5xc62aquuti
title: In the merge, rank 'unknown' as not-worse than any known severity (compare…
type: chore
created: '2026-12-14T02:46:21Z'
author: sofa
source: null
external_ref: sofa:review-finding:9f22cc2c22070a6876a6871bca9349089cc1a0969ba0fa828edf4f73e49e83d4
links:
- type: discovered-from
  target: sofa-9b06dca675d87f3647fbf4dd8da18ac0
- type: blocks
  target: sofa-wh2twg6czeiud7x7
attachments: []
---

Independently found by the review of sofa-9b06dca675d87f3647fbf4dd8da18ac0 (pull request #120) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/delivery.py review_result severity-merge compare and SEVERITY tuple (src/sofa/delivery.py:224 and the SEVERITY.index comparison inside review_result)
scenario: Two reviewer reports of the same defect collide on the new attribution+path+cause key; one carries confirmed severity 'critical', the other 'unknown', and the 'unknown' report is processed second.
expected: The merged finding keeps the confirmed 'critical' severity: 'unknown' records missing evidence, not a worse outcome than an evidenced critical.
observed: SEVERITY.index ranks 'unknown' above 'critical', so the later 'unknown' report replaces the stored record; the confirmed critical label and the critical report's own scenario/evidence text are lost from the merged record.
evidence: Head fb9d8214 review_result contains `if previous is None or SEVERITY.index(f["severity"]) > SEVERITY.index(previous["severity"])`; base f09bf8b5 had the identical comparison as `SEVERITY.index(f["severity"]) > SEVERITY.index(findings[key]["severity"])` — the change refactors the target variable without altering the ranking, and SEVERITY = (trivial, minor, major, critical, unknown) puts unknown last. Reachability rises because the cause key makes same-defect collisions the designed common path, whereas the legacy key needed byte-identical scenario prose. Established by reading the diff and head, not by executing a reproduction.
suggested fix: In the merge, rank 'unknown' as not-worse than any known severity (compare known severities only; a known level always stays over 'unknown') and add unit cases: critical-then-unknown and unknown-then-critical both store 'critical'. This item predates this change and must not hold this pull request.
