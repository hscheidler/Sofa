---
schema: 1
id: sofa-lu24llhgrthp2skq
title: Prove the lint/type/suite watchers are non-vacuous and the tooling change is
  packaging-only
type: chore
created: '2026-12-12T01:00:14Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

Orphaned branch `sofa/task-sofa-114a5fc38db2b657ca21ea8f3acf919d` (commits ahead of `main`, no tracker record).

Branch subject: "Prove non-vacuity, regressions, diff scope and tooling-only packaging".

Reconstructed intent: demonstrate that `ruff`/`mypy`/`unittest` catch real errors and that the tooling change touches only `pyproject.toml`/`requirements.txt`.

Verify against the current `main` before implementing; the branch may already be superseded (parts of this work landed during the ottoman/test-pass changes). Reuse or close the issue after that check.
