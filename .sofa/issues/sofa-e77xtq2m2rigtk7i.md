---
schema: 1
id: sofa-e77xtq2m2rigtk7i
title: 'Read config/process/process.mvp.yaml: if its validate-and-merge merge step
  can…'
type: chore
created: '2026-12-14T01:05:43Z'
author: sofa
source: null
external_ref: sofa:review-finding:831c9f02d901422cf7338db4451b12b2f6640d3f5f56a56ff4d793128d1fb64d
links:
- type: discovered-from
  target: sofa-bea6c7825498d4cad751ba5a55cdf095
attachments: []
---

Independently found by the review of sofa-bea6c7825498d4cad751ba5a55cdf095 (pull request #115) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: config/process/process.mvp.yaml — validate-and-merge merge step routes (file not in this diff)
scenario: A Chufu mvp profile is loaded and validated, and its merge step later reports a conflict outcome during a run.
expected: Symmetric guarantees across profiles: either the mvp profile declares and has pinned merge.conflict: rework the way the sofa profile now does, or evidence shows mvp's merge step cannot emit conflict and promote's in-promoter handler disposes of it for every project.
observed: The sofa profile gained the route and its required-route pin; the mvp profile deliberately did not (src/sofa/profile.py scoping comment: 'the Chufu mvp profile does not declare the route'), so mvp validation does not require the route and mvp's conflict disposition rests entirely on the in-promoter handler.
evidence: src/sofa/profile.py:265-272 scoping comment and sofa-only required-route row; config/process/process.sofa.yaml merge route hunk; process.mvp.yaml not supplied; promote.py not in the diff; task notes state the conflict handler is in-promoter and c1-c6 do not depend on this route.
suggested fix: Read config/process/process.mvp.yaml: if its validate-and-merge merge step can report conflict, add merge.conflict: rework with a matching required-route row (or a documented exemption) and confirm promote's in-promoter conflict disposition covers mvp runs; record that check before rating further. This item must not hold this pull request.
