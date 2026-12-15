---
schema: 1
id: sofa-sy6llyqkxqbpvyzz
title: File a dedicated task to reconcile kinds before wiring parse_triggers to the…
type: chore
created: '2026-12-13T10:02:38Z'
author: sofa
source: null
external_ref: sofa:review-finding:3b4a2dc35a186760c9d3c9aa48bbc00064093e5c33c31cba2b699f3c24a5a4a7
links:
- type: discovered-from
  target: sofa-8864f9bae27286bfd112f77b5fbfc3f4
- type: blocks
  target: sofa-72bej2xubdc6najb
attachments: []
---

Independently found by the review of sofa-8864f9bae27286bfd112f77b5fbfc3f4 (pull request #83) and filed rather than fixed there.

severity: major
attribution: pre-existing-unrelated
location: src/sofa/triggers.py:16-22,25 (TRIGGER_KINDS, REQUIRED_TIME) against config/process/process.sofa.yaml scheduling.triggers entries (file unread; kinds per implement and verify handovers)
scenario: A later step wires parse_triggers to the live profile's scheduling.triggers — the module's stated purpose ('Parse the scheduling.triggers entries of a process profile').
expected: Every entry the profile declares parses into a Trigger; the parser raises only for genuinely malformed entries.
observed: Per the implement and verify handovers, the live profile declares kinds 'ready-work' and 'gate-resolved-or-expired', neither in TRIGGER_KINDS, so parse_triggers raises TriggerConfigError('unknown trigger kind at index N') on the first such entry and the profile cannot load through this parser. Not reachable in this change: nothing calls parse_triggers yet, and the five-kind contract was pinned by the task's done criteria before implementation.
evidence: Code side confirmed by reading the supplied module: unknown kind raises at the kind check, table holds exactly interval/schedule/condition/event/manual. Profile side reported-only: implement handover 'profile triggers use kinds ready-work / gate-resolved-or-expired ... not in TRIGGER_KINDS' and verify retrospective repeat the same claim; I could not read the file.
suggested fix: File a dedicated task to reconcile kinds before wiring parse_triggers to the profile. It must first decide intent — extend TRIGGER_KINDS with the profile's kinds (mapping declared fields and inert rules per kind) versus migrating profile entries to the five declarative kinds — then implement. Do not add the profile kinds inside this change without that decision: a guessed mapping would make the parser silently accept entries nothing can dispatch, which is worse than the current loud reject. This reconciliation must not hold this pull request: nothing is wired, all pinned criteria pass, and the risk is already recorded in both prior handovers.
