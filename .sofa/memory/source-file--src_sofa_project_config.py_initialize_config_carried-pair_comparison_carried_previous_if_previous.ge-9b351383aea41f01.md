---
schema: 1
key: source-file--src_sofa_project_config.py_initialize_config_carried-pair_comparison_carried_previous_if_previous.ge-9b351383aea41f01
created: '2026-12-18T00:14:42Z'
expires: null
status: active
source:
- sofa-170cdd330137f5a4eb48602c9d47877d
links: []
supersedes: []
---

{"created": "2026-12-18T00:14:42Z", "evidence": "Base hunk in the diff: previous.get called unconditionally at the old carry line; head hunk keeps an unconditional previous.get in the carried comparison while bound_models and _refuse_stale_binding both isinstance-guard dicts. Static reasoning against base and head; not executed (a corrupt-operator.json init case exists in neither suite).", "expected": "A non-mapping stored binding is refused by name (unreadable operator state - restore or delete operator.json and rerun) or tolerated as an empty carry, consistent with how the same file's read failures are otherwise handled.", "id": "operator-json-non-mapping-carry-crash", "location": "src/sofa/project_config.py initialize_config, carried-pair comparison (carried = previous if (previous.get('base'), previous_model) == (base, model) else {})", "observed": "AttributeError from calling .get on a non-dict previous; the same crash exists at base (base code called previous.get('base')/previous.get('model') on the same value), so this change neither introduced nor newly exposed it - head only moved the tolerant stale check earlier while the carry comparison stayed unguarded.", "path": "src/sofa/project_config.py initialize_config, carried-pair comparison (carried = previous if (previous.get('base'), previous_model) == (base, model) else {})", "revision": "7a392d7597f4e3aeb0492f103d3285d85ecd5591", "scenario": "private/operator.json exists but contains valid JSON that is not a mapping (hand edit or partial write leaving a list/string); a later sofa init reads it, the hoisted _refuse_stale_binding returns early on the non-dict, and init proceeds to the carry comparison where previous.get is called.", "severity": "minor", "source": "sofa-170cdd330137f5a4eb48602c9d47877d"}
