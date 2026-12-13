---
schema: 1
key: triggers
created: '2026-12-13T06:23:43Z'
expires: null
status: active
source:
- sofa-ngg7pgy3c4wipkvn
links:
- process
- architecture
- component-controller
- scope
supersedes: []
---

The trigger / schedule engine (planned; requirements §5, process-definition §5). NOT built yet — this is
the agreed design from work item sofa-ngg7pgy3 ("Add process triggers"), kept so a later agent does not
re-derive it.

  Module        new src/sofa/triggers.py — a pure parser / evaluator / persistence; no threads. It reads
                `scheduling.triggers` from the project profile (config/process/process.sofa.yaml).
  Kinds         ready-work, gate-resolved-or-expired, interval {every}, schedule {at},
                condition {queue, test, value}, event {name}, manual {name}.
  Actions       enqueue, pause-processes, resume-processes.
  Where it runs controller.advance() evaluates the engine after the existing poll_at gate and before the
                ledger gate, then applies the returned actions — so every Store write stays on the controller
                thread.
  Implicit      ready-work is the existing poll; gate-resolved is the existing claim re-evaluation; both are
                no-ops inside the engine.
  Fire keys     idempotent, because an event can arrive more than once: interval = floor(now/every),
                schedule = date+at, condition = edge re-armed only after the state clears, event = caller key,
                manual = operator key. Deterministic id-from-key (the planning.py pattern): the same key
                returns the existing item, a differing body is refused.
  Persistence   the fire keys and the pause set live in state_dir(repo)/triggers.json — restart-safe and
                outside the project tree.
  Pull / push   pull: ready-for-implementation count 0 -> enqueue one intake on sofa:q-internal-issues per
                empty edge. push: rework count >= the configured threshold -> pause the processes that output
                ready-for-implementation, resume when it falls below.
  Manual/event  requests arrive as socket dicts in serve_clients(), are appended under the controller lock,
                and are drained in advance(); the reply is accepted, not fired synchronously.

Why it matters: the scheduled producers (ktlo-producer, refactoring-producer, self-improvement) all depend on
this engine (see the scope note). The measured-threshold records (requirements §6.16) are part of the same
milestone.
