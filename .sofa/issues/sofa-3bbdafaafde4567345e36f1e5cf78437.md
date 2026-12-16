---
schema: 1
id: sofa-3bbdafaafde4567345e36f1e5cf78437
title: Assert protected sensor resolves under standard suite loader
type: task
created: '2026-12-15T12:19:43Z'
author: sofa
source: null
external_ref: sofa:task:sofa-3bbdafaafde4567345e36f1e5cf78437
links:
- type: parent-child
  target: sofa-nqnxb2doox5y5uwq
- type: validates
  target: sofa-0d0f4d146138946b3eab51845619cecb
- type: validates
  target: sofa-c72f9b465d8020dc10732e27be91ca93
- type: validates
  target: sofa-2dbbf5de7678224b1a79222f13797d9e
- type: blocks
  target: sofa-d620278c199634e52399abd88fda0041
attachments: []
---

Author tests/sofa/test_worker_git_no_args_sensor_collected.py: case test_zero_arg_git_sensor_resolves_under_suite_loader. Use unittest.defaultTestLoader.loadTestsFromName on the C1 dotted name, assert the result is a real TestCase and not unittest.loader._FailedTest (countTestCases alone never proves resolution). Second case walks unittest.defaultTestLoader.discover('tests', top_level_dir='.', pattern='test_*.py') recursively and asserts the C1 id string is present in collected ids; supply the walker inline since C3 text names undefined _walk. Then run full unfiltered suite from process.sofa.yaml:341 and record passed/failed/total, settling the 790 vs 792 count arithmetic. Invariant: suite green at this head; discovery drop of the sensor fails the suite, not merely a count.
