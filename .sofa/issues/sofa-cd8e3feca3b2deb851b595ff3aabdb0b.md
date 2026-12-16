---
schema: 1
id: sofa-cd8e3feca3b2deb851b595ff3aabdb0b
title: Add suite-integrity sensor for uncollected test modules
type: task
created: '2026-12-15T13:08:09Z'
author: sofa
source: null
external_ref: sofa:task:sofa-cd8e3feca3b2deb851b595ff3aabdb0b
links:
- type: discovered-from
  target: sofa-ma4ygejib4nl7f2i
- type: validates
  target: sofa-4beed8048455270d702760f97f90e54e
- type: validates
  target: sofa-5122c000e10d8d01b0d968f79d7390bf
- type: validates
  target: sofa-b109a31f933af857397e47ef25eafdf5
attachments: []
---

Mechanism: operational sensor. Add a suite-integrity check under src/sofa/checks.py run alongside the configured unit command, importing each tests/**/test_*.py with PYTHONPATH=src and asserting a non-zero collected case count; report module path plus import error tail. Wire it as a named command in config/process/process.sofa.yaml project_checks commands so check-build emits it. Cost: one import pass over ~60 test modules per check run (no test bodies executed); adds runtime to check-build, not to product paths.
