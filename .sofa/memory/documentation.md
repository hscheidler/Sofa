---
schema: 1
key: documentation
created: '2026-12-12T21:30:00Z'
expires: null
status: active
source: []
links:
- project
- architecture
- design-decisions
supersedes: []
---

Two bodies of documentation describe this system, and they overlap. The split:

  docs/design/*.md  (design documents)   the intent: what the system should be and why. Human-authored and
                                          human-owned; normative; long-form; changed deliberately and reviewed.
                                          This is the authority when the two disagree. requirements.md (the spec),
                                          process-definition.md (the process and its gaps), work-item-schema.md
                                          and issue-tracker-design.md (data), project-structure.md (layout),
                                          dashboard-design.md (the dashboard).
  docs/design/requirements.md §7             admission, author, reader and staleness rules: pointer and
                                          one-line summary only, never a competing copy of them.
  .sofa/memory/*.md (memory notes)       the map of the system as it actually is: where things live, the current
                                          wiring, the vocabulary, and the facts agents found unintuitive or
                                          unexpected. Agent-written, short, a graph with several entry nodes;
                                          each note records its source and date; a scheduled step corrects it
                                          against the code. Optimized for navigation and context, not for reading.

Rules
  1. Normative statements (a requirement, a rule, a decision with its rationale) are authored in a design doc.
     Memory holds a pointer and a one-line summary, never a competing copy.
  2. Operational statements (file -> role, a label, current wiring, a surprising fact) are authored in memory.
     A design doc may reference memory rather than restate it.
  3. On conflict the design doc wins; the memory audit corrects the note against the code and the design docs.
  4. A change to intent updates the design doc; a change to the code updates the memory notes. A task that
     changes behaviour is not done until both agree — "keep documentation in sync with implementation".

So: reach for docs/design when you need the contract or the why; reach for memory when you need to find your way
or avoid a known surprise.
