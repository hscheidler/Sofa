---
schema: 1
id: sofa-aft2cdwigt4c7xgr
title: in the create-failure catch, best-effort shutil.rmtree(target,…
type: chore
created: '2026-12-15T17:05:29Z'
author: sofa
source: null
external_ref: sofa:review-finding:644517dc17d38d3026d5b138a43d44467595d8787ee32a4a8d74e50175ef8bb5
links:
- type: discovered-from
  target: sofa-f3deb4108756fe85e52bd371f5fb78f6
attachments: []
---

Independently found by the review of sofa-f3deb4108756fe85e52bd371f5fb78f6 (pull request #244) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/install/install.py:138-145 (venv-create branch, unchanged by this diff)
scenario: venv.EnvBuilder(with_pip=True).create(target) fails midway (for example disk full or EACCES during ensurepip) after bin/python already exists; the pre-existing OSError catch logs and returns None leaving the partial target directory in place; on any later run python.is_file() is true so the create branch is skipped and recovery depends entirely on the pip-repair path succeeding or on an operator removing the directory
expected: a failed venv creation should not leave a half-built venv that later runs treat as an existing gateway; the failure path should best-effort remove the partial target or otherwise force clean recreation
observed: the create-failure catch only logs and returns None with no cleanup of target; the diff under review does not touch this branch (C4 mutation confirms the branch is intact), so this predates the change
evidence: supplied diff context plus guard evidence for C4 (missing-python branch intact: create venv, catch OSError, log, return None); static reasoning over the multi-step EnvBuilder create; no reproduction run attempted
suggested fix: in the create-failure catch, best-effort shutil.rmtree(target, ignore_errors=True) before returning None so the next run recreates the venv cleanly; file as its own work item, it must not hold this pull request
