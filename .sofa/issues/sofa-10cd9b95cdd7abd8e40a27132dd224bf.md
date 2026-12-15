---
schema: 1
id: sofa-10cd9b95cdd7abd8e40a27132dd224bf
title: Group open PRs by state in report
type: task
created: '2026-12-14T17:18:53Z'
author: sofa
source: null
external_ref: sofa:task:sofa-10cd9b95cdd7abd8e40a27132dd224bf
links:
- type: parent-child
  target: sofa-4wtrq7katbadttn2
- type: validates
  target: sofa-1cab312423b744d960e807ce3178f361
- type: validates
  target: sofa-869738e19006514e8b50ae923f8ee39c
- type: validates
  target: sofa-9caac355bb6841ae2d0e5120b6f3836c
- type: validates
  target: sofa-2418eb05406123b76d1b2161a4069085
- type: blocks
  target: sofa-ususzp5n5sqmaon4
attachments: []
---

report.build adds pull_requests key.
Buckets in_review, gated, abandoned, parked_open.
Sort oldest first, cap 12.
Render PULL REQUESTS block after FAILED WORK.
Local metadata only, no network.
Add report tests here.
Existing report output unchanged without PR metadata.
