---
schema: 1
key: schema-diwan
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- architecture
- component-ledger
supersedes: []
---

The diwan SQLite ledger (.sofa/ledger.db). USD is stored as integer pico-dollars.

pool(soft, hard, period, paused, reset_at)     the project cap (pico-USD) and the pause state
runs(id, item, family, step, pin, period, ceiling, tokens, iterations, state, trace, output, report,
     timestamp, error, error_class)             one reserved step run; state reserved -> ... -> publishing ->
                                                done | failed | cancelled
requests(id, run, route, max_input, max_output, state, receipt, actual, input, output, cost)
                                                one metered provider request; state pending -> settled |
                                                not-sent | interrupted
corrections(item, round_id, cap)               rework/correction budget per item
events(at, kind, detail)                       append-only ledger events (incl. model holds)
holds(key, detail)                             operator holds that pause admission
deliveries(item, base, head, repo, state, evidence)   accepted deliveries (delivery.py)
experiment(...), followup(key, detail), raw_copies(...)   experiment/recovery bookkeeping
