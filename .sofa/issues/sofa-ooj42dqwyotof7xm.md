---
schema: 1
id: sofa-ooj42dqwyotof7xm
title: Widen the same handler to also catch UnicodeDecodeError (or catch ValueError
  in…
type: chore
created: '2026-12-15T07:55:50Z'
author: sofa
source: null
external_ref: sofa:review-finding:7dff377393b8fc94b376f00db6f2ff5f0df8237dfa12db3300c23c36ff413c86
links:
- type: discovered-from
  target: sofa-1e213293e390433cc166df3070a46ab6
- type: duplicates
  target: sofa-bd2tlm5okf3al2sp
attachments: []
---

Independently found by the review of sofa-1e213293e390433cc166df3070a46ab6 (pull request #156) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py:431 (reconcile else-branch except tuple)
scenario: A state file holds bytes that are not valid UTF-8 (e.g. a half-written file truncated mid-codepoint or corrupted bytes); an operator runs reconcile().
expected: Per the change's stated intent that a corrupt or half-written state file must not abort the scan: reconcile() names the file with an 'unreadable state:' entry and continues, returning list[str].
observed: read_text(encoding='utf-8') raises UnicodeDecodeError before json.loads runs; UnicodeDecodeError is neither json.JSONDecodeError, AttributeError nor OSError, so it escapes the handler and reconcile() aborts with a traceback, reporting no problems for that run.
evidence: Static reading of the head hunk: except (json.JSONDecodeError, AttributeError, OSError) at src/ottoman/store.py:431; Path.read_text decodes before json.loads, and UnicodeDecodeError is a sibling ValueError, not a JSONDecodeError subclass. Not executed in this review; the C2 oracle only exercises b'{' (JSONDecodeError).
suggested fix: Widen the same handler to also catch UnicodeDecodeError (or catch ValueError in place of json.JSONDecodeError) and append the identical 'unreadable state:' entry; add an oracle case writing invalid UTF-8 bytes to one state file.
