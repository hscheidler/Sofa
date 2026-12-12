---
schema: 1
key: component-store
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- architecture
- schema-ottoman
supersedes: []
---

src/sofa/storage.py - the Store adapter over ottoman, presenting the shapes the workflow reads (description,
created_at, metadata.sofa). src/ottoman/ - the git-plain-files tracker: issues are issues/<id>.md (YAML front
matter + body) with operational state in issues/<id>.state.json; memory notes are memory/<key>.md; history is
history/<id>.jsonl. A single writer is assumed; writes are atomic (temp + os.replace).
See schema-ottoman for the fields.
