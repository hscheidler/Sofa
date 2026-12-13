---
schema: 1
id: sofa-vllkrzyb2eu3n43n
title: 'Before wiring parse_triggers to the live profile: (1) run the check above
  and…'
type: chore
created: '2026-12-13T10:02:34Z'
author: sofa
source: null
external_ref: sofa:review-finding:61258291bd6527c5c68fe7e48704e72d1a44b2f6c936338609098d778b67e99b
links:
- type: discovered-from
  target: sofa-8864f9bae27286bfd112f77b5fbfc3f4
- type: duplicates
  target: sofa-sy6llyqkxqbpvyzz
attachments: []
---

Independently found by the review of sofa-8864f9bae27286bfd112f77b5fbfc3f4 (pull request #83) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: config/process/process.sofa.yaml scheduling.triggers (pre-existing entries) vs src/sofa/triggers.py:16-22 (TRIGGER_KINDS); rejection raised at src/sofa/triggers.py:55-58
scenario: A future change wires parse_triggers to the live profile's scheduling.triggers, the module's declared purpose, and the profile is parsed as-is.
expected: Every trigger kind the live profile declares parses without error into a record with its declared fields.
observed: TRIGGER_KINDS holds only interval, schedule, condition, event, manual; the profile reportedly declares kinds ready-work and gate-resolved-or-expired (verify-done handover for this task), so parsing the live profile raises TriggerConfigError 'unknown trigger kind' for each such entry. parse_triggers has no caller in head, so nothing fails today. Folded into this item's scope because no consumer exists and the pinned contract scoped inert to missing keys: non-Mapping entries raise AttributeError at :49 instead of TriggerConfigError, and blank every/at strings ('') parse as configured at :66-73, bypassing the inert rule the module docstring promises ('would let it fire').
evidence: Confirmed in the reviewed diff: TRIGGER_KINDS = (interval, schedule, condition, event, manual) at src/sofa/triggers.py:16-22 and TriggerConfigError for kinds outside it at :55-58. Not confirmed by me: the profile's declared kinds come from the verify-done handover (remains field); I had no file access. Check to run: grep -n -A4 'triggers:' config/process/process.sofa.yaml and list the declared kinds.
suggested fix: Before wiring parse_triggers to the live profile: (1) run the check above and reconcile the vocabulary - extend TRIGGER_KINDS or map ready-work/gate-resolved-or-expired onto supported kinds; (2) add a guard test that parses the live profile's scheduling.triggers without raising; (3) pin the invalid-input surface (non-mapping entries, blank every/at strings) with explicit TriggerConfigError or inert semantics. Not part of this PR: the change is unwired and its pinned contract (five kinds, missing-key inert rule, unknown-kind rejection, config keys 3/60) is met.
