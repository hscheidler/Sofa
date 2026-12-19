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

src/sofa/quality.py - monthly smell scan and quality heatmap component.

Discovers ownership components (memory notes, structural manifests, model grouping), invokes the existing
smell mapping skills over bounded slices, computes project-relative 0-100 scores plus raw
smell density per KLOC with coverage, writes snapshots and the human-readable report under .sofa/quality,
and fires the monthly-heatmap schedule once per month. It files no work issues. src/sofa/quality_scan.py
is the compute-worker entry point for the scheduled run; `sofa quality scan` and `sofa quality report`
are the on-demand CLI.
