---
schema: 1
id: sofa-jd6sqlovjgw5tott
title: Extract one atomic-write helper instead of three diverging copies of the same
  recipe
type: chore
created: '2026-12-22T23:43:56Z'
author: sofa
source: null
external_ref: sofa:quality-review:1b9c7b9ccb895b96bb94d5f50a37e0aa
links:
- type: duplicates
  target: sofa-d4crc56vynjuurd2
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component gateway · file level
Location: src/sofa/gateway_admin.py:write_config / save_binding; src/sofa/provider_budget.py:remember
Observed: Three differently-behaving copies of one persistence algorithm; permissions and temp naming differ silently between them.
Expected: One atomic_write helper (with explicit permission argument) is the single definition of the recipe; all three callers delegate and no longer repeat mkdir/temp/os.replace.
Evidence: Recorded observation: 'The same atomic-write recipe is re-implemented three times: mkdir(mode=0o700, parents=True, exist_ok=True), write to a sibling temp file, then os.replace(temp, path). The temp-file naming differs … while write_config/save_binding use `path.with_name("." + path.name + ".new")` while remember uses `path.with_name(path.name + ".new")` — and only save_binding applies chmod(0o600) after the replace, so the three copies already disagree on the permission hardening they each claim to provide.'
Suggested change: Add a shared atomic_write(path, text, *, mode) helper (e.g. in gateway.py or a small fs util) that does mkdir(0o700), dot-temp naming, write and os.replace, and optional chmod; call it from write_config, save_binding and remember.
Impact: medium · Effort: s · Confidence: high
Check/sensor: `grep -rn "os.replace" src/sofa/gateway_admin.py src/sofa/provider_budget.py` returns exactly one definition site (inside the helper); `python -m unittest tests.sofa.test_gateway_admin tests.sofa.test_provider_budget` remains green.
Affected paths: src/sofa/gateway_admin.py, src/sofa/provider_budget.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

write_config, save_binding and provider_budget.remember each re-implement mkdir(mode=0o700, parents=True) + write sibling temp + os.replace, and they already disagree: write_config/save_binding use `'.' + path.name + '.new'` while remember uses `path.name + '.new'`, and only save_binding chmods 0o600 after the replace. The copies cost comprehension (a reviewer must diff three recipes to know whether atomicity/permissions hold) and have drifted on exactly the property users care about. Extract a single `atomic_write(path, text, mode=...)` in one module and call it from all three places.
Finding key: atomic-write-duplication
