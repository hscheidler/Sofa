---
schema: 1
id: sofa-e3f4bbd11d1dcdeb3a61cd15861d74cf
title: Declare heatmap and scan steps plus three processes
type: task
created: '2026-12-15T10:40:11Z'
author: sofa
source: null
external_ref: sofa:task:sofa-e3f4bbd11d1dcdeb3a61cd15861d74cf
links:
- type: parent-child
  target: sofa-opzbazxh3uwrhlks
- type: validates
  target: sofa-8f39c9d13667687df4c8d612fe8a3fe6
- type: validates
  target: sofa-24d196038439ca7104e709110ddfce5c
- type: validates
  target: sofa-b5b7cad4b2e564290691097f98b86254
- type: blocks
  target: sofa-3a3773979ba329c8018954fff7da3f17
attachments: []
---

Two edits in config/process/process.sofa.yaml. One: six steps in steps block after line 176: compute-heatmap (compute, requires defect_fixes, open_defects, change_history, smell_maps, writes_to internal-enhancements), rank-quality-areas (model, role work, skill review-change-coordinator, cost m), select-review-skill (model, role work, skill review-change-coordinator, cost s), review-quality-area (model, role work, skill review-change-coordinator, cost m), monthly-cross-cutting-review (model, role work, skill review-change-coordinator, cost m), file-quality-issue (model, role work, skill generate-refactoring, cost s). Two: three processes after self-improvement at line 327: code-quality-heatmap in: [] graph compute-heatmap out internal-enhancements; quality-review-scan in: [] graph rank-quality-areas -> select-review-skill -> review-quality-area -> file-quality-issue out internal-issues; cross-cutting-review-scan in: [] graph monthly-cross-cutting-review -> file-quality-issue out internal-issues. Must hold: every graph step declared (src/sofa/profile.py:232-234); each process has out; internal-issues keeps single consumer internal-intake (src/sofa/profile.py:305-312); planning_order untouched and test_profile.py:60-83 still equals served reversal; no new queue. Smell skills stay unbound: compute-heatmap takes smell_maps as input, no smell model step declared. Add tests/sofa/test_quality_schedule.py asserting the three processes and six steps exist and children graphs resolve.
