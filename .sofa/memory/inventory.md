---
schema: 1
key: inventory
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- architecture
- project
- process
- component-controller
- component-runner
- component-planner
- component-delivery
- component-gateway
- component-store
- component-ledger
- component-config
- component-quality
- labels-and-cursors
supersedes: []
---

Where to look in this repository (src layout).

Source:
  src/sofa/         the factory (see component-* notes)
  src/ottoman/      the issue tracker: store.py (front-matter .md + .state.json), model.py, schema.py, ids.py
  src/diwan/        the SQLite spend/reservation ledger (__init__.py)
  src/install/      the installer (install.py)
  config/           process/ (profiles + process graphs), skills/<kind>/<name>/SKILL.md, blurbs/, workflows/,
                    models/, gateway/ (LiteLLM catalog)
  tests/{sofa,ottoman,diwan,install}   unittest

Where to look for a fact:
  step order and eligibility      src/sofa/controller.py (ready(), ordered_steps())
  retry counter                   label sofa:retry:<step>:N (controller.failed_issue)
  step cursor                     label sofa:next-<step>; the entry step is claimed by its queue alone
  which steps read the source     src/sofa/research.py RESEARCH_STEPS
  ledger schema                   src/diwan/__init__.py (note schema-diwan)
  store schema                    note schema-ottoman
  the provider key / gateway      src/sofa/gateway_admin.py, src/sofa/provider_budget.py (note budget-model)
