---
schema: 1
key: component-quality
created: '2026-12-19T12:00:00Z'
expires: null
status: active
source: []
links:
- architecture
- inventory
supersedes: []
---

src/sofa/quality.py - monthly smell scan, quality heatmap and code-review hookup component.

Discovers ownership components (memory notes, structural manifests, model grouping), invokes the existing
smell mapping skills over bounded slices, computes project-relative 0-100 scores plus raw
smell density per KLOC with coverage, writes snapshots and the human-readable report under .sofa/quality,
and fires the quality schedules. The monthly project-wide review perspectives run right after the smell
scan; daily component/class/function/file review tasks are taken lowest heatmap quality first and tracked
in review-state.json. Reviews file evidence-backed refactoring issues into intake (intake_evidence enables
refactoring fast-track), reuse open duplicates by appending occurrences, and never file heatmap work
items. src/sofa/quality_scan.py is the compute-worker entry point; `sofa quality scan|report|review` are
the on-demand CLI.
