---
schema: 1
id: sofa-bzdbcy376tc46kms
title: 'Fixed in head by this change: read impl[''impl''][''base''], need() a 40-hex
  value,…'
type: chore
created: '2026-12-14T04:57:53Z'
author: sofa
source: null
external_ref: sofa:review-finding:b9ec56ac9545f23137bb94efbb1c199562009430329bd2b5a7b5ea7e866b6977
links:
- type: discovered-from
  target: sofa-b2d8782656998bfae045095b04c560ca
- type: duplicates
  target: sofa-35qvdp5g6jhstv53
attachments: []
---

Independently found by the review of sofa-b2d8782656998bfae045095b04c560ca (pull request #124) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/promote.py:271 (base revision); fixed at src/sofa/promote.py:279-283 in head
scenario: A review files a pre-existing-unrelated follow-up citing a path (e.g. src/sofa/only_base.py) that exists at the reviewed base but was deleted or rewritten by head; in base, file_followup anchors the filed item's snapshot to rev-parse HEAD^{commit}, so the recorded revision cannot see the cited code the review examined.
expected: The filed item's sofa.source.revision must point at the commit the review diff was taken against (impl.base), so a later reader can open every cited path at the recorded revision.
observed: In base: metadata.sofa.source.revision = checkout HEAD; citations can reference files absent there. In head: revision = m['impl']['base'] validated 40-hex and lowercased; FollowupRevisionAnchorTests asserts revision == impl.base and != repo HEAD, FollowupSnapshotTests runs git cat-file -e <revision>:<path> for a file deleted at HEAD — both green.
evidence: Base hunk deletes the line revision = self.git(self.repo, 'rev-parse', 'HEAD^{commit}') (old :271); head reads base at :279-283 and logs pr_base at :301-302. Guards C1/C6: the re-anchor-to-HEAD mutation turns both cases red, proof pass; protected sensor red-before 643/644; full suite 686/686 exit 0.
suggested fix: Fixed in head by this change: read impl['impl']['base'], need() a 40-hex value, record metadata.sofa.source.revision = base.lower(), emit pr_base on review.followup_filed. No further action; no separate work item needed.
