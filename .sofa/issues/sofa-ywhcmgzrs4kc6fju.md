---
schema: 1
id: sofa-ywhcmgzrs4kc6fju
title: Locate the resolver pinned by…
type: chore
created: '2026-12-16T17:05:22Z'
author: sofa
source: null
external_ref: sofa:review-finding:76f992b918a7fd2528036e79c13fcabba65bd95942fe18c1eddda131a6c6ea2c
links:
- type: discovered-from
  target: sofa-b7bd81221bdbfcbde951ae8d68cdaf6f
- type: blocks
  target: sofa-4bz6jjdxuajjolbo
attachments: []
---

Independently found by the review of sofa-b7bd81221bdbfcbde951ae8d68cdaf6f (pull request #276) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/controller.py:152-162 (profile_name) beside the declared-name resolver pinned by tests.sofa.test_profile_declared.ProfileNameDeclaredTest (source module not supplied)
scenario: A future edit changes declared-profile resolution rules (new template key, different validation); the two resolver copies are updated unevenly.
expected: One shared declared-profile resolver serves both the runner's declared/resolved binding recording and the controller's concurrency caps.
observed: Two resolver implementations exist on main: the runner-side one pinned by tests.sofa.test_profile_declared.ProfileNameDeclaredTest (profile key returned, planner fallback, ValueError on missing/empty name) and the controller's — before this change an inline expression with the divergent silent 'or "mvp"', after it a local profile_name copy with matching semantics. The duplication predates this change; this change narrowed the semantic gap but did not consolidate the copies.
evidence: tests.sofa.test_profile_declared.ProfileNameDeclaredTest cases in the head inventory describe the same resolution semantics as the new controller.profile_name; concurrency_limits already lazily imports from sofa.profile (load_profile) two lines below the call site. The resolver's source module and signature were not supplied, so reuse feasibility is unverified.
suggested fix: Locate the resolver pinned by tests.sofa.test_profile_declared.ProfileNameDeclaredTest; if it is importable from the controller without an import cycle, import it in concurrency_limits and delete the local copy; otherwise move profile_name into sofa/profile.py next to load_profile and import it from there.
