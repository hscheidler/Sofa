---
schema: 1
key: component-planner
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- architecture
- component-runner
- schema-ottoman
supersedes: []
---

src/sofa/project_planner.py - planning steps (internal-intake, enhancement, internal-defect, imported-*).

Builds the step bundle, routes the model (classifier_op sends classification steps to the local flat-rate
classifier), serves the read-only /source snapshot, and projects the step output through checked_output.
Planning steps in RESEARCH_STEPS get the inspect_source, search_issues and read_memory tools; the snapshot
carries the item's own sofa/task-* branch as origin/<branch> so a reconciliation item can diff it.
