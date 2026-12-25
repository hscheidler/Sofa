---
schema: 1
id: sofa-fa8043d5eb5a45a63ae970da3ff01d1d
title: Quality state writes are not confined against symlinked state directories
type: task
created: '2026-12-23T20:31:45Z'
author: sofa
source: null
external_ref: sofa:task:sofa-fa8043d5eb5a45a63ae970da3ff01d1d
links:
- type: parent-child
  target: sofa-ksbtta7yjnopyqp5
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component quality · component level
Location: src/sofa/quality.py:_quality_root/_atomic_write
Observed: A symlinked `.sofa/quality` parent redirects `mkstemp` and `os.replace` to the symlink target directory.
Expected: Quality state directories and files should be verified to resolve inside the scanned repository, reject symlinked state paths, and use no-follow/openat-style operations where supported.
Evidence: `_quality_root(repo)` returns `Path(repo) / ".sofa" / QUALITY_DIR`; `_atomic_write` calls `path.parent.mkdir(parents=True, exist_ok=True)`, creates a temp file with `tempfile.mkstemp(..., dir=str(path.parent))`, and then `os.replace(tmp, path)`. There is no realpath or symlink check before writing.
Suggested change: Resolve and validate the quality state root is a real directory within `repo` before writing, reject symlinked `.sofa`/`quality` components, and use a safe atomic-write helper that does not follow untrusted symlinks.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Add a test that creates `.sofa/quality` as a symlink to an external temporary directory, invokes a state-writing quality operation, and asserts no file is created outside the repo; run `python -m unittest discover -s tests -p test_quality.py`.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Quality state is written under `<repo>/.sofa/quality` using path operations that follow symlinked parent directories. If the scanned repository can introduce a symlink for `.sofa` or `.sofa/quality`, scan output and status files can be created or replaced outside the repository.
Finding key: quality-state-symlink-write

Pinned intake evidence: {"expected":"Quality state directories and files should be verified to resolve inside the scanned repository, reject symlinked state paths, and use no-follow/openat-style operations where supported.","location":"src/sofa/quality.py:_quality_root/_atomic_write","observed":"A symlinked `.sofa/quality` parent redirects `mkstemp` and `os.replace` to the symlink target directory.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"Quality state is written under `<repo>/.sofa/quality` using path operations that follow symlinked parent directories. If the scanned repository can introduce a symlink for `.sofa` or `.sofa/quality`, scan output and status files can be created or replaced outside the repository.","sensor":"Add a test that creates `.sofa/quality` as a symlink to an external temporary directory, invokes a state-writing quality operation, and asserts no file is created outside the repo; run `python -m unittest discover -s tests -p test_quality.py`."}
