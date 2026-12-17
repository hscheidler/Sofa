---
schema: 1
id: sofa-roygwoqmvjr4d2ho
title: Read src/sofa/deploy.py and confirm settings(profile_doc) exists and returns…
type: chore
created: '2026-12-16T17:03:38Z'
author: sofa
source: null
external_ref: sofa:review-finding:e0f0a75dba4d44c2911ce6c6c606a52bbf109ec49049ce990c473be65c12fd0c
links:
- type: discovered-from
  target: sofa-9d46a361d03eb8150e9049b35da2337e
attachments: []
---

Independently found by the review of sofa-9d46a361d03eb8150e9049b35da2337e (pull request #282) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: src/sofa/deploy.py settings(profile_doc)
scenario: The next implementer or reviewer needs the C2 settings() clause established against head b81173b3: deploy.settings(profile_doc) returns self_deploy.after_merges with an absent block defaulting to 1, a present 0 reading as 0 rather than the default, and a positive count passing through. In the supplied packet the pinning legs in tests/sofa/test_deploy.py::SettingsTests are gated on 'deploy is None or not hasattr(deploy, "settings")' and no record shows them executing, and src/sofa/deploy.py is not included.
expected: src/sofa/deploy.py defines settings(profile_doc) that reads self_deploy.after_merges with absent => 1 and present-0 => 0, and the SettingsTests settings assertions execute green against it, so the config added by this change has a working reader.
observed: Not establishable from the supplied evidence. verify-done scored C2 pass on the bound case plus the green suite plus the positive_int mutation proof and handed the settings() confirmation to review ('confirm settings(profile_doc) exists ... if absent, file follow-up item'); the review packet omits deploy.py, so the hypothesis that the reader is absent can be neither confirmed nor refuted here. Filed as its own bounded check: it does not hold this change, whose diff touches only process.sofa.yaml, profile.py and test_deploy.py.
evidence: Verification record for C2 (verdict pass) with the stated caveat that the deploy.settings() legs are hasattr-gated and deploy.py is untouched by the diff; verify handover remains/next ask exactly this confirmation; checks: ruff and mypy zero diagnostics, full suite 1263/1263 exit 0 at head b81173b3 vs 1262/1262 at baseline b5eeda2.
suggested fix: Read src/sofa/deploy.py and confirm settings(profile_doc) exists and returns self_deploy.after_merges with absent => 1 and present-0 => 0; if the function is absent, implement it or file the missing reader as its own defect item before the self-deploy trigger can fire.
