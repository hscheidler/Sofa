---
schema: 1
key: component-ledger
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- architecture
- schema-diwan
- budget-model
supersedes: []
---

src/diwan/ - the SQLite spend and reservation ledger at .sofa/ledger.db.

admit() reserves a step's worst-case cost (ceiling/tokens/iterations); begin_request() books a request
against the reservation; settle() records the provider receipt's actual cost. The pool's soft/hard limits are
Sofa's own cap; the provider's remaining credit is a second, hard ceiling. See schema-diwan.
