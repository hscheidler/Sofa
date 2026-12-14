---
schema: 1
id: sofa-vf5nmg5yvlqluwwp
title: 'Deciding question for the owner: does the store promise power-loss durability…'
type: chore
created: '2026-12-13T12:15:26Z'
author: sofa
source: null
external_ref: sofa:review-finding:446dbc71cc423a9877cec3b5e0bd07c62cb91a7c7e9f89051e1a48b9c8b3db45
links:
- type: discovered-from
  target: sofa-666403d64b43e6c993e2b6f5c66c2230
- type: blocks
  target: sofa-6oixxpcelakn44hf
attachments: []
---

Independently found by the review of sofa-666403d64b43e6c993e2b6f5c66c2230 (pull request #91) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py _atomic_write_bytes/_atomic_write (present at base c7e2e3e8, unchanged by this diff): mkstemp -> fdopen('wb') -> os.replace with no os.fsync of the temp file or the containing directory
scenario: The process survives but the machine loses power (or the kernel panics) right after os.replace; on reboot the rename may not have reached stable storage, so a recent write reverts to the previous file content or the file's newest bytes are lost, with no error reported to callers.
expected: Either the store's documented crash contract covers only process-crash atomicity (then document that limit), or a completed write is durable across power loss (then fsync the temp file before replace and fsync the parent directory after).
observed: No fsync anywhere in the write path; the in-code comment claims only within-directory atomicity, which is true. This change neither causes nor worsens the gap — it adds hashes that make post-crash master/state mismatches detectable, which is complementary to durability, not a substitute.
evidence: Direct read of the head and base write path; no crash-rig reproduction run (no authorization to stress storage; judged statically).
suggested fix: Deciding question for the owner: does the store promise power-loss durability or only atomicity across process crashes? If durability is in scope, fsync the temp file before os.replace and fsync the parent directory after, and extend the atomic-write comment; if not, document the limit. Within any plausible scope the rating stays at most minor (rare, localized).
