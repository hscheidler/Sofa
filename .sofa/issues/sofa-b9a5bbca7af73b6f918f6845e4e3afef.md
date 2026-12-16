---
schema: 1
id: sofa-b9a5bbca7af73b6f918f6845e4e3afef
title: 'Acceptance: c4-profile-graph'
type: chore
created: '2026-12-16T20:30:38Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-b9a5bbca7af73b6f918f6845e4e3afef
links: []
attachments: []
---

{"artifact":"tests/sofa/test_profile.py::ProfileTests","check":"`PYTHONPATH=src python -m unittest tests.sofa.test_profile -k declares_memory` (green now, must stay green) plus new assert: load_profile('sofa') step scan-retrospectives is mechanism compute with command, self-improvement in graph.","expected":"Profile loads; scan-retrospectives is a compute step with a runnable command; graphs still validate","id":"c4-profile-graph","kind":"executable"}
