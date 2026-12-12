---
schema: 1
key: scope
created: '2026-12-12T21:30:00Z'
expires: null
status: active
source: []
links:
- project
- process
- documentation
supersedes: []
---

What is in the current milestone and what is deliberately deferred, so a scope-check can decide without
re-reading the whole gap table. The authority is docs/design/requirements.md (the requirements) and
docs/design/process-definition.md §7 (the gaps); this note is a pointer plus the short answer.

In scope (built)
  one project per installation; intake -> planning -> implement -> review -> merge on the project's own repo
  ottoman tracker + diwan ledger; the planning pipeline and the implement/validate-and-merge processes
  manual gates answered by an operator (decisions.decide); per-alias context windows; the project memory graph

Deferred (declared, not built) — do not treat absence as a defect
  external processes 1a-1e (no GitHub/Codeberg/Jira adapter, sanitizer or quarantine)
  the agent message board (Ask the Expert) and the Workbench human inbox (M2) — decisions answered manually
  merge queue and hosted CI: merge runs as one serialized compute step + a human approval
  scheduled producers (ktlo-producer, refactoring-producer, self-improvement): need the trigger engine §5
  memory maintenance: the scheduled re-check that corrects stale notes (§7) is not scheduled yet
  measured-threshold records (§6.16); multi-tenancy (one installation, several teams) is an aspiration only

When an intake item asks for something in the Deferred list, that is a scope decision for a person, not a
defect. When it asks for something in scope that is missing, it is a real gap.
