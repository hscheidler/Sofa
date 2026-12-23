---
schema: 1
id: sofa-t2jtpudwahagd7mg
title: Split the quality module into cohesive submodules
type: chore
created: '2026-12-23T10:28:26Z'
author: sofa
source: null
external_ref: sofa:quality-review:8807559fb0a884dfc89cbc8052cd3422
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component quality · component level
Location: src/sofa/quality.py:<module>
Observed: All responsibilities live in one flat module with module-level constants and free functions; callers import quality for discovery, scanning, review and reporting.
Expected: Separate cohesive modules/packages (e.g., components/ownership, scan, scoring, report, review, process_state) with narrow public interfaces, so changes to reporting or gateway binding do not force edits across scan/scoring code.
Evidence: Module is 2006 nonblank lines and contains unrelated clusters: _memory_component_notes/_manifest_components (discovery), _list_repo_files/_explicit_owner/_owner_map (ownership), _smell_prompt/_read_skill (prompt assembly), default_model_call (HTTP/model gateway), _scan_slices (orchestration), _score_snapshot (scoring/normalization), render_report/_delta_section/_trend_section (reporting), active_scan_status/_pid_alive/SCAN_STATUS_FILE (process state).
Suggested change: Extract component discovery/ownership, scan orchestration, scoring, reporting, review orchestration and process-state code into separate modules under a sofa.quality package; keep quality.py as a thin facade for public functions.
Impact: high · Effort: l · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_quality tests.sofa.test_quality_schedule tests.sofa.test_quality_html; then inspect src/sofa/quality.py for module boundaries and run a dependency check on the extracted modules.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

quality.py is a single ~2000-line module owning component discovery, file enumeration/ownership, skill prompt assembly, model invocation, slice orchestration/coverage, scoring/normalization, Markdown/HTML reporting, snapshot history and process-liveness state. A plausible change—adding a smell family or changing coverage accounting—must edit QUALITY constants plus _scan_slices, _score_snapshot, _delta_section, render_report and _trend_section. The lack of package boundaries makes unrelated change drivers converge on one file and prevents callers from using scoring without the full scan/report stack.
Finding key: quality-module-split
