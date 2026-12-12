---
schema: 1
key: component-config
created: '2026-12-12T07:38:34Z'
expires: null
status: active
source: []
links:
- architecture
- inventory
- budget-model
supersedes: []
---

config/ - the project profile and the operator's approved choices.

process/          process graphs and per-step settings (skill, role, cost band, requires)
skills/<kind>/<name>/SKILL.md   the prompt a step runs (process, review, smell)
blurbs/, workflows/, models/, gateway/   common activity blurbs, workflow selection, model timing, LiteLLM catalog
Machine state (not in the repo): operator.json holds the model binding (implementer/verifier/classifier and
rates) and the budget; the ledger and logs live under the project's .sofa/.
