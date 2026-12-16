---
schema: 1
id: sofa-ee16ecffd00d2878dd3630ba2dcd27f1
title: '>>> title

  - Assert pinned sensors collected in suite

  <<<'
type: task
created: '2026-12-15T12:00:26Z'
author: sofa
source: null
external_ref: sofa:task:sofa-ee16ecffd00d2878dd3630ba2dcd27f1
links:
- type: discovered-from
  target: sofa-nqnxb2doox5y5uwq
- type: validates
  target: sofa-29eceee5fd81403ecdb0f410b7883d82
- type: validates
  target: sofa-97b917f2dc917c9fb78805809c2803d3
attachments: []
---

>>> problem
- Unfiltered suite judged by counts only (src/sofa/checks.py:88-97).
- Absent module shrinks Ran count, stays green.
- Review counts 790+1 vs 792/792 ambiguous.

change
- Add pinned sensor ids to project_checks unit-tests entry (config/process/process.sofa.yaml:341).
- In checks.run run one probe for those dotted names after unit-tests.
- Fail with diagnostic naming each unresolved id.

cost
- One extra python startup per check run, ~0.5s.
- One import per pinned name.
- Not in a runtime hot path.
<<<
