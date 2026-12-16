---
schema: 1
id: sofa-b7c2dbea645cf22a14badfdcb83d7792
title: Mark diwan requests.max_input unit and stamp legacy rows
type: task
created: '2026-12-16T10:39:34Z'
author: sofa
source: null
external_ref: sofa:task:sofa-b7c2dbea645cf22a14badfdcb83d7792
links:
- type: discovered-from
  target: sofa-62a4wmnu46lbpkt7
- type: validates
  target: sofa-0872ef4c0e0260c2ac153c9822a49845
- type: validates
  target: sofa-8690f9d886a4844c7b5508df3331bcf0
- type: blocks
  target: sofa-4vwewkijc7awi2y6
attachments: []
---

Add unit marker for diwan requests.max_input and migration stamping pre-existing rows. Location: src/diwan/__init__.py:99 (schema), :493 begin_request INSERT. Shows: which unit each row carries, so a report/dashboard/budget audit reading mixed-era rows can separate byte rows from token rows. Cost: ALTER TABLE plus accessor, mirrors runs column migration at :126-135; small constant read cost per INSERT. Done: executable test opens a ledger holding a marker-less row and asserts the row is reported as pre-marker/unknown unit; second test asserts new rows carry the current unit.
