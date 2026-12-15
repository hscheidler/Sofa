---
schema: 1
id: sofa-mlzbts3ak35nyz2v
title: Self-deploy after N merged changes (default N=1)
type: chore
created: '2026-12-13T22:31:21Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-ht7wbbknw7pp577n
- type: blocks
  target: sofa-jtwe3x77r7xe7o2m
attachments: []
---

# Self-deploy after N merged changes (default N=1)

Sofa can deliver a change to its own codebase end-to-end (task -> branch -> review -> merged Codeberg PR), but
it cannot **deploy** it: the running factory executes the installed copy, and a merge to `origin/main` changes
nothing for the running process.

## Observed
- The launcher `~/devtools/bin/sofa` inserts **`~/devtools/libexec/sofa`** first on `sys.path`, so the
  controller and workers run the *installed* code, not the `/mnt/fast/Sofa/src` checkout.
- Nothing in the running system reinstalls or relaunches itself after a self-merge: there is no `sofa
  deploy`/`update` command, and `sofa launch` does not reinstall.
- Two places *hint* a relaunch is needed but never perform it: `Promoter.refresh_main` fast-forwards the
  project checkout after a merge (so the next task branches from the merged revision) and the controller
  refuses a changed workflow with "workflow changed on disk; drain and relaunch to apply it"
  (controller.py:447).
- In practice deployment is **operator-driven**: each wake the operator runs sync + reinstall + graceful drain
  + relaunch by hand.

## Fix
A configurable self-deploy threshold: count own merges that change the deployable set and, once the count
reaches N (default **1**), self-deploy at a safe point.

1. **Count**: increment when a merge lands on `origin/main` touching the deployable paths (`src/`, `tests/`,
   `config/`, `pyproject.toml`, `README.md`, `docs`, `requirements.txt`). A `.sofa`-only (tracker) commit does
   not count.
2. **Deploy at a safe point**: only when no step is in flight, then sync the checkout (never resetting
   `.sofa`), reinstall (`src/install/install.py --prefix <prefix>`), and relaunch. Use a **graceful drain** -
   never `--force` - which waits for the running step up to its deadline; once long steps are resumable,
   resume the drained step instead.
3. **Config**: `self_deploy.after_merges: 1` (validated positive int; 0 disables). Read from the process /
   profile config.
4. **Recoverable**: record the revision the running factory was installed from. A crash mid-deploy is retried
   on the next launch, and the counter resets only after a successful relaunch on the new revision.
5. **Visible**: surface the pending self-change count and the deployed revision in `sofa status` / the report.

## Acceptance
- With `self_deploy.after_merges: 1` and one merged self-change, the running factory deploys it (reinstall +
  relaunch) with no operator action, at a safe point.
- The deploy revision is recorded; a crash during deploy is recoverable (retried), and the counter resets only
  after a successful relaunch on the new revision.
- A `.sofa`-only commit does not trigger a deploy.
- The drain is graceful (no `--force`); a long in-flight step is waited for (or resumed once steps are
  resumable).
