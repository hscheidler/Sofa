---
schema: 1
id: sofa-ec5m3i2d55yszfhv
title: Research steps cannot read the project store, so gate and tracker facts are
  guessed
type: chore
created: '2026-12-15T00:00:43Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-kmpgamvxkh3kpa3n
- type: blocks
  target: sofa-zhe5rrur6eltkqxd
attachments: []
---

# Research steps cannot read the project store, so gate and tracker facts are guessed

## Observed

Retrospectives from the planning/research steps keep reporting that the `.sofa` tracker and step logs are
absent from the research snapshot:

- `o4851ze7` (enhancement design): "Store checkout (.sofa) and tracker index absent; three gate records
  unverified first-hand" — wanted the `.sofa` store mounted so gate metadata and step logs could be read
  directly.
- `e6eoey7n` (scope-check): "Tracker files (.sofa/issues) absent from /source; item state only via
  `search_issues`", with candidate bodies truncated.
- `2db5emsz` (dedupe): "Tracker files (.sofa/issues) absent from /source; candidate body truncated".
- `v6synokym` (classify): "Read decide and tick bodies...", same gap.

Every affected step falls back to `search_issues` keyword queries or takes the item's claims on trust; gate
records, linked issues and prior step logs cannot be checked at all.

## Expected

The research/planning sandbox gives a read-only view of the project store — at least `.sofa/issues` (title,
status, labels, links, metadata) and the read-only step logs — or the model-facing store tools expose the same
fields in full. Facts a step must judge (gate metadata, issue links, prior step outputs) are verifiable
first-hand rather than inferred from truncated search results.

## Acceptance

- A planning step can list/read an issue's links, labels/status and its gate metadata, and read a prior step's
  log, from its sandbox without mutating anything.
- A retro-worthy fact ("gate id X is closed", "issue Y links Z") is checkable in one call; no step has to say
  "unverified first-hand" because the store is absent.
