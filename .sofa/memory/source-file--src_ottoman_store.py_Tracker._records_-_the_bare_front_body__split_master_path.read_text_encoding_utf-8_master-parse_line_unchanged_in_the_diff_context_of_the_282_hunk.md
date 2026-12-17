---
schema: 1
key: source-file--src_ottoman_store.py_Tracker._records_-_the_bare_front_body__split_master_path.read_text_encoding_utf-8_master-parse_line_unchanged_in_the_diff_context_of_the_282_hunk
created: '2026-12-17T11:22:03Z'
expires: null
status: active
source:
- sofa-1e213293e390433cc166df3070a46ab6
links: []
supersedes: []
---

{"created": "2026-12-17T11:22:03Z", "evidence": "Static read of the supplied diff context for _records; the failure mode is evidenced by the green unreadable-master and front-matter-list cases, which prove _split_master and record parsing raise on damaged masters.", "expected": "The read sweep degrades with the same damage posture this change gives the state half: name the damaged master or skip it, mirroring reconcile's unreadable-master naming (green tests.ottoman.test_reconcile_unreadable_master cases) and the guarded memory-note sweep.", "id": "read-sweep-malformed-master-abort", "location": "src/ottoman/store.py, Tracker._records() - the bare 'front, body = _split_master(path.read_text(encoding=\"utf-8\"))' master-parse line, unchanged in the diff context of the +282 hunk", "observed": "Unchanged from base b3cda375: the diff context shows the master-parse line bare while this change guarded only _records' state half, history and memory parsing. The launch-seam case test_a_master_whose_front_matter_is_a_list_is_reported_not_raised shows the same failure mode exists and is caught at the launch seam, not inside _records. No head-inventory case drives list() over a malformed master.", "path": "src/ottoman/store.py, Tracker._records() - the bare 'front, body = _split_master(path.read_text(encoding=\"utf-8\"))' master-parse line, unchanged in the diff context of the +282 hunk", "revision": "b3cda375f23275beb2450f05008e44f0ff2690ce", "scenario": "A master .md whose front matter is missing, malformed YAML, or parses to a list is present while a caller walks the read side: list(), ready() or snapshot() reaches _records and the parse error escapes the generator, aborting the caller's sweep with an exception.", "severity": "minor", "source": "sofa-1e213293e390433cc166df3070a46ab6"}
