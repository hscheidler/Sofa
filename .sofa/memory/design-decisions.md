---
schema: 1
key: design-decisions
created: '2026-12-12T21:30:00Z'
expires: null
status: active
source: []
links:
- architecture
- project
- documentation
- schema-ottoman
- schema-diwan
- budget-model
supersedes: []
---

Decisions that are easy to re-litigate, with where the rationale lives. Normative text is in docs/design/;
this note is the index so an agent does not re-derive a settled choice or "fix" it back.

  Tracker           Beads is replaced by ottoman, a git-plain-files tracker (.sofa/issues/*.md + *.state.json).
                    The ledger package is diwan. Rationale: docs/design/issue-tracker-design.md; schema-ottoman,
                    schema-diwan. Do not reintroduce bd/dolt links.
  Budget            One OpenRouter key is shared by every consumer, so budget belongs to the provider: Sofa
                    reads effective_budget.remaining_usd from GET /api/v1/key and its own cap is min(cap, provider).
                    A 402 is credit-exhausted, not a step failure. See budget-model.
  Gateway           One machine-level LiteLLM gateway shared by every Sofa instance; sofa gateway manages it,
                    sofa init only validates it. Catalog: config/gateway/strata.yaml.
  Context window    Each alias declares context_tokens in config/models/planner-timing.json; a missing alias is
                    refused before the ledger admits the run (per-model, not global).
  Manual gates      A gate is a prerequisite of its waiter: the waiter carries the blocks link to the gate
                    (waiter -> gate). The operator answers with decisions.decide (no CLI yet).
  Reclaim           Claims are leases; reclaim is event-driven (launch releases orphaned claims, a killed step
                    releases its own). Lease expiry is only a crash backstop, never a heartbeat.
  Merge conflicts   A branch that conflicts with main is parked for a person with the conflicting files named;
                    a rework on the old base cannot remove the conflict.
  Correctness gate  Nothing merges without an independent verifier and a protected-test pass; the implementer may
                    not edit a protected acceptance test (the runner judges test integrity from the diff).
