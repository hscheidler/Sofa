---
schema: 1
id: sofa-opvt446fvpgtknvk
title: 'Next investigation: list the declared kind values under scheduling.triggers
  in…'
type: chore
created: '2026-12-13T10:02:36Z'
author: sofa
source: null
external_ref: sofa:review-finding:4fea5435b83ea088bfba5254f5479f9ba9a70b64856ef54cd0a445c2cd526fac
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
location: config/process/process.sofa.yaml scheduling.triggers (kinds ready-work, gate-resolved-or-expired per implementer handover) vs src/sofa/triggers.py:16-22
scenario: When a later task wires parse_triggers to the live profile, the first entry with kind ready-work or gate-resolved-or-expired hits the unknown-kind branch and raises TriggerConfigError at profile load.
expected: Before wiring, either TRIGGER_KINDS covers every kind the profile declares or the profile is migrated to the declared five kinds.
observed: TRIGGER_KINDS is exactly {interval, schedule, condition, event, manual} (pinned by test_parses_interval_schedule_condition_event_manual); the live profile reportedly declares kinds outside that set.
evidence: The mismatch is stated in the implementer handover; the supplied diff does not include the profile's triggers block, so it is unconfirmed by this review.
suggested fix: Next investigation: list the declared kind values under scheduling.triggers in config/process/process.sofa.yaml, then either extend TRIGGER_KINDS or migrate the profile; record the check before scheduling the wiring task.
