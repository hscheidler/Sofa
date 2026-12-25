---
schema: 1
id: sofa-6vn7nlaagjjqy54v
title: Guard the .sofa/quality state directory against symlink redirection before
  writing
type: chore
created: '2026-12-23T10:56:49Z'
author: sofa
source: null
external_ref: sofa:quality-review:251269c24455069bde1ec256281b7818
links:
- type: duplicates
  target: sofa-ksbtta7yjnopyqp5
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component quality · function level
Location: src/sofa/quality.py:_quality_root/_atomic_write
Observed: A repository containing `.sofa/quality` as a symlink to another directory causes `mkdir`, `mkstemp`, and `os.replace` to operate in the symlink target, so scanning an untrusted checkout can create or overwrite files outside the checkout.
Expected: Quality state writes either fail closed when any state-directory component is a symlink or write only beneath a resolved state root inside the repository using no-follow semantics.
Evidence: `_quality_root(repo)` is `Path(repo) / ".sofa" / QUALITY_DIR`; `_atomic_write` then does `path.parent.mkdir(parents=True, exist_ok=True)`, `tempfile.mkstemp(..., dir=str(path.parent))`, and `os.replace(tmp, path)`. There is no `is_symlink()` or resolved-path containment check in the visible write path.
Suggested change: Resolve and validate the quality state root once before use, reject symlinked `.sofa`/`quality` components, and create state files with a containment check (for example verifying the resolved parent starts with `Path(repo).resolve()` before `mkstemp`/`os.replace`).
Impact: high · Effort: m · Confidence: high
Check/sensor: Add a test creating a temporary repository with `.sofa/quality` symlinked to an outside directory, run `quality.discover_components(repo)` or `scan_project(repo)`, and assert the outside directory remains untouched and a `QualityError` is raised; run `python -m unittest tests.sofa.test_quality`.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Quality state is written into the scanned repository under `.sofa/quality`. If that path (or its parent) is a symlink in the checkout, the atomic-write helper follows the symlink and writes snapshot, report, component-map, scan-status, and review-state files outside the repository. State-directory resolution should reject symlinked parents or otherwise enforce containment.
Finding key: quality-state-dir-symlink-write
