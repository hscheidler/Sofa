---
schema: 1
key: source-file--src_sofa_project_config.py_initialize_config_carried-pair_statement_after_the_bound_models_legacy_fallback_head_
created: '2026-12-17T21:24:15Z'
expires: null
status: active
source:
- sofa-170cdd330137f5a4eb48602c9d47877d
links: []
supersedes: []
---

{"created": "2026-12-17T21:24:15Z", "evidence": "Diff-removed base lines vs diff-added head lines for the same statement; _refuse_stale_binding's isinstance guard in the same function scope as the contrast.", "expected": "A corrupted operator state file is refused with a named message telling the operator which file is unusable, as the change's own _refuse_stale_binding does for the same input.", "id": "init-carried-pair-unguarded-non-dict-operator-json", "location": "src/sofa/project_config.py initialize_config, carried-pair statement after the bound_models legacy fallback (head ~:900-905)", "observed": "The carried line calls previous.get('base') on the unguarded value, so a list or scalar operator.json aborts init with a bare AttributeError. The identical expression existed at base ('carried = previous if (previous.get(\"base\"), previous.get(\"model\")) == (base, model) else {}' in the removed diff lines), so this change did not cause it; the change even added an isinstance(previous, dict) guard one statement earlier for the legacy model fallback while leaving this one bare.", "path": "src/sofa/project_config.py initialize_config, carried-pair statement after the bound_models legacy fallback (head ~", "revision": "7a392d7597f4e3aeb0492f103d3285d85ecd5591", "scenario": "operator.json exists but holds a JSON document that is not a mapping (corrupted write, hand edit); init reads it and reaches the carried-pair comparison.", "severity": "minor", "source": "sofa-170cdd330137f5a4eb48602c9d47877d"}
