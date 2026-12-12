---
schema: 1
key: project
created: '2026-12-12T21:30:00Z'
expires: null
status: active
source: []
links:
- architecture
- conventions
- process
- scope
- inventory
- labels-and-cursors
- budget-model
- documentation
supersedes: []
---

The project as an entity: what it is, the rules it follows, and where its people-facing guidance lives.
Entry node — start here for "how should I do this?" as opposed to "how is the system shaped?" (architecture).

  Served backlog        the project's own issues in this repository (see inventory, labels-and-cursors)
  Guidelines and rules  conventions (how code and tests are written), process (the steps and queues)
  Scope                 scope (which requirements are in this milestone and which are deferred)
  Money and vocabulary  budget-model, labels-and-cursors
  How the system is built  architecture (component-* and schema-* notes)

Normative project guidance (requirements, process definition, the work-item schema, decisions and their
rationale) lives in docs/design/, the human-owned authority. This note and its links are the agent-facing
index and the facts that are easier to read here than to re-derive; see documentation for the split.
