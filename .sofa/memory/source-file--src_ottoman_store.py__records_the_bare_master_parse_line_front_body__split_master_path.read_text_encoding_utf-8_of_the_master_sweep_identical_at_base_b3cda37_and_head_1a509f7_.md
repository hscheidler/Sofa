---
schema: 1
key: source-file--src_ottoman_store.py__records_the_bare_master_parse_line_front_body__split_master_path.read_text_encoding_utf-8_of_the_master_sweep_identical_at_base_b3cda37_and_head_1a509f7_
created: '2026-12-17T12:42:56Z'
expires: null
status: active
source:
- sofa-1e213293e390433cc166df3070a46ab6
links: []
supersedes: []
---

{"created": "2026-12-17T12:42:56Z", "evidence": "Head diff context line for _records showing the bare _split_master over read_text with no try; inventory scan at head 1a509f7 finds no listing-with-damaged-master case.", "expected": "The listing walk survives on-disk master damage the way this change's state-half guard already does for unparseable state halves: name or hold the damaged record and keep the walk running.", "id": "list-walk-aborts-on-damaged-master-half", "location": "src/ottoman/store.py _records — the bare master parse line `front, body = _split_master(path.read_text(encoding=\"utf-8\"))` of the master sweep (identical at base b3cda37 and head 1a509f7)", "observed": "Unchanged by this change and outside its stated promise: the head comment's survival guarantee is scoped to a state file that cannot be parsed, the master-half line gained no guard, and no inventory case runs a listing over a damaged master — tests.ottoman.test_reconcile_unreadable_master covers the reconcile sweep, and the new guard files pin claim-by-id and list only for damaged state halves.", "path": "src/ottoman/store.py _records — the bare master parse line `front, body = _split_master(path.read_text(encoding=\"utf-8\"))` of the master sweep (identical at base b3cda37 and head 1a509f7)", "revision": "b3cda375f23275beb2450f05008e44f0ff2690ce", "scenario": "A master .md that is invalid UTF-8 (or otherwise fails _split_master) sits on disk: any listing walk — tracker.list() and the tasklist/dashboard paths that read through it — raises out of the walk on that file instead of showing the record held or named, until a person repairs it.", "severity": "minor", "source": "sofa-1e213293e390433cc166df3070a46ab6"}
