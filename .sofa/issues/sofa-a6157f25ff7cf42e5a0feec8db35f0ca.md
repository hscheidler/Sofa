---
schema: 1
id: sofa-a6157f25ff7cf42e5a0feec8db35f0ca
title: Serialize pool admission test and keep structured refusal asserts
type: task
created: '2026-12-22T23:30:09Z'
author: sofa
source: null
external_ref: sofa:task:sofa-a6157f25ff7cf42e5a0feec8db35f0ca
links:
- type: parent-child
  target: sofa-yqk67vgpnz34owrc
- type: blocks
  target: sofa-2d9b0257143792e68bbe1b6a72e89fbe
attachments: []
---

tests/sofa/test_runner.py:AccountingTests.test_pool_admission_excludes_same_model_same_issue_and_non_pool_runs: delete `with concurrent.futures.ThreadPoolExecutor(2) as pool:` block at `pool.map(lambda p: Ledger(self.path).admit([p]), (a, b))`; admit candidate a then candidate b on main thread, assert both runs truthy. Keep every existing `assertRaisesRegex` refusal block ("already has an active run", "classification slot occupied", "invalid project classification slot") and the cancel/get assertions untouched. Leave whole-dict equality in AccountingTests.test_structured_output_required and test_reporting_blocks_accept_extra_fields_and_blank_free_text byte-identical.
