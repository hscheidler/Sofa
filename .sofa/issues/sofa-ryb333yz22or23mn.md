---
schema: 1
id: sofa-ryb333yz22or23mn
title: Commit the tracker to git periodically (N changes or M minutes)
type: chore
created: '2026-12-13T06:48:26Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Commit the tracker to git periodically (N changes or M minutes)

The tracker is git-plain files under `.sofa/` (`issues/<id>.md` + `<id>.state.json`, `memory/<name>.md`,
`history/<id>.jsonl`). The live store accumulates uncommitted changes: today it is only committed on an
ad-hoc "save the store" commit, so it drifts far behind (right now dozens of changed and new files sit
uncommitted). The tracker is the system of record; it should not sit uncommitted for long, and a second
checkout should not see a stale store.

Add a periodic commit so the store is never far behind. Commit (and push to origin) when EITHER

  - the number of changed store files since the last store commit reaches **N**, OR
  - **M** minutes have elapsed since the last store commit,

whichever comes first, and **only when there is at least one change** (never an empty commit). N and M
are configurable; defaults N = 100 changed files, M = 60 minutes.

Notes:
  - Count changes over the store paths only (`.sofa/issues`, `.sofa/memory`, `.sofa/history`, and the
    planning lock `sofa-planning.lock`) — never the code tree.
  - Use a stable, recognisable commit subject (e.g. "Save the live work-item store") so the cadence is
    auditable.
  - Push to `origin main` so another checkout and the operator see the current store. The research
    snapshot already strips `.sofa`, so committing it does not leak the tracker into the checkout.
  - Survive a restart: derive the change count from `git status` on demand and the elapsed time from the
    last store commit's timestamp, so nothing extra needs to persist.
  - Configurable where the project's other knobs live; defaults N = 100 changes, M = 60 minutes.
