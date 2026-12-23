---
schema: 1
id: sofa-ro3nkstqgooubvyh
title: Conformance tests write fixed-name evidence artifacts into the current working
  directory
type: chore
created: '2026-12-21T06:38:18Z'
author: sofa
source: null
external_ref: sofa:quality-review:c9a19de306ba720fa6eb4585f550481a
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component delivery · component level
Location: tests/sofa/delivery_conformance.py:CompiledDelivery / ReviewResumeAfterKill evidence writes; json.loads(Path("fixture.json").read_text())
Observed: Cross-run shared mutable files in cwd, with the fixture loaded from an implicit location.
Expected: Per-test directories for evidence output and an explicit, test-owned fixture path.
Evidence: Fixed-name writes `Path(...).write_text(...)` for delivery-evidence.json and review-evidence.json; every test class loads `fixture.json` from the current directory although the file is not created by the test module.
Suggested change: Pass root into the evidence writers and write under root (or a tempfile.mkdtemp per case); resolve fixture.json via a module-relative path.
Impact: low · Effort: s · Confidence: low
Check/sensor: Run the two classes twice in parallel (or with a pre-seeded stale evidence file) and assert results are unchanged; after the change, assert the artifacts land under the case's TemporaryDirectory and no file is created in cwd.
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

CompiledDelivery writes delivery-evidence.json and ReviewResumeAfterKill writes review-evidence.json with Path(...).write_text(...) into whatever directory the suite is launched from, and all four classes read fixture.json from the current working directory. These names are shared across invocations: a parallel or repeated run silently overwrites another run's evidence (or another class's fixture), and the tests assume a writable, isolated cwd. Because the artifacts are inputs to later assertions, a clobbered file changes what the test observes. Expected: artifacts are written under the test's TemporaryDirectory (or a per-run unique directory) and fixture.json is resolved from a path the test itself derives, so runs cannot observe each other's state.
Finding key: conformance-evidence-in-cwd
