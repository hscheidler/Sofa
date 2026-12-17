---
schema: 1
id: sofa-k4k65oeblwdzd44l
title: Open the token file once with os.open(O_RDONLY|O_NOFOLLOW), apply the same…
type: chore
created: '2026-12-16T23:42:34Z'
author: sofa
source: null
external_ref: sofa:review-finding:753df190f1ce582b067efe11d1c2c70143f7754f06f0f4701acfbbe3fd7f1b06
links:
- type: discovered-from
  target: sofa-186d64fbb89e9be00342b7dfa681b761
- type: duplicates
  target: sofa-kzrmf7xo33kdhryk
attachments: []
---

Independently found by the review of sofa-186d64fbb89e9be00342b7dfa681b761 (pull request #300) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/forge.py forge_token (code moved verbatim from Worker.forge_token at base 76ff2d50)
scenario: Between path.stat() and path.read_text(), the token-file path is replaced with a symlink or a different file; the ownership, symlink and mode checks validated the old object but the read follows the new one.
expected: The private-regular-file-you-own-mode-600 enforcement and the token read observe the same file object.
observed: stat() and read_text() are two separate path lookups, so the enforced check and the read can race onto different files; the move to forge.py is byte-identical to the removed lines at base, so the race predates this change and the relocation neither introduces nor newly exposes it.
evidence: Code read at head 1a840abf and the identical sequence visible as removed lines in the implement.py diff hunk at base 76ff2d50; not executed.
suggested fix: Open the token file once with os.open(O_RDONLY|O_NOFOLLOW), apply the same private-regular-file-owned checks to os.fstat of that descriptor, and read the token from the descriptor so check and read cannot observe different files.
