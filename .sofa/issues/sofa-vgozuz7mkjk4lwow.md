---
schema: 1
id: sofa-vgozuz7mkjk4lwow
title: In forge.forge_token, wrap path.stat() and path.read_text in a try/except…
type: chore
created: '2026-12-16T23:42:12Z'
author: sofa
source: null
external_ref: sofa:review-finding:6f3664d48572e67a9072e6a3251d66142d818fe79799721f644a24e58c86a0b6
links:
- type: discovered-from
  target: sofa-186d64fbb89e9be00342b7dfa681b761
attachments: []
---

Independently found by the review of sofa-186d64fbb89e9be00342b7dfa681b761 (pull request #300) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/forge.py forge_token, stat/read of the configured forge_token_file (body moved verbatim from implement.py Worker.forge_token; head 1a840abf)
scenario: An operator configures forge_token_file in operator.json but the file does not exist (moved, deleted, or a typo in the path); the Worker method is called.
expected: A named refusal in the same contract the method already uses for every other misconfiguration: raise Refused naming the path (the mode/ownership/symlink branches do), so callers and the failure classifier see one error contract.
observed: path.stat() runs unconditionally once a file name is configured and raises a raw FileNotFoundError before any is_file/symlink/mode check, so a missing configured file surfaces as an unnamed OSError where the method's own contract raises the named Refused for a symlink, wrong owner or loose mode. The removed implement.py hunk contains the identical `info = path.stat()` line, and no new caller was wired ('No call sites changed yet'), so this change neither caused nor newly exposed it - reachability is unchanged.
evidence: Diff of src/sofa/forge.py and the removed implement.py hunk read at head 1a840abf; no case in the runner inventory drives a configured-but-missing token file; handling above the Worker methods is not in the reviewed packet (evidence gap stated, not assumed).
suggested fix: In forge.forge_token, wrap path.stat() and path.read_text in a try/except OSError that raises Refused('forge token file configured but unreadable or missing: {path}'), mirroring the existing mode-600 refusal, and pin it with a case.
