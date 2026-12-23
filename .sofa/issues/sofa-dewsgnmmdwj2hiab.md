---
schema: 1
id: sofa-dewsgnmmdwj2hiab
title: Do not mutate sys.path at import time in quality_scan
type: chore
created: '2026-12-23T11:01:54Z'
author: sofa
source: null
external_ref: sofa:quality-review:1084563d56323049996683ef80824c39
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component quality · class level
Location: src/sofa/quality_scan.py:17
Observed: Module import mutates global interpreter state; the path entry persists and is not restored.
Expected: Importing the module has no global side effects; path adjustment is limited to script execution or replaced by package installation/runpy.
Evidence: Top-level code after imports: `sys.path.insert(0, str(Path(__file__).resolve().parents[1]))` executes on import, before def main.
Suggested change: Move the path insert under `if __name__ == "__main__":` or set it only when __package__ is absent; prefer invoking via installed package or python -m with explicit PYTHONPATH.
Impact: low · Effort: s · Confidence: high
Check/sensor: Add a test that snapshots sys.path, imports sofa.quality_scan, and asserts no permanent entry was added; or run `python -I -c 'import sofa.quality_scan; print(sys.path[0])'`.
Affected paths: src/sofa/quality_scan.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

quality_scan.py executes sys.path.insert(0, ...) at module import. Any importer (tests, controller, another worker) gets a process-global import-path mutation, which can shadow installed packages and creates order-dependent shared state. The isolated-mode entry point only needs this when run as a script.
Finding key: quality-scan-sys-path-import
