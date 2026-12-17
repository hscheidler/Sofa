---
schema: 1
id: sofa-kzrmf7xo33kdhryk
title: Open the file once (os.open, with O_NOFOLLOW where available), fstat the opened…
type: chore
created: '2026-12-16T22:43:45Z'
author: sofa
source: null
external_ref: sofa:review-finding:50c4383664bc0a51816301a8a0d31af1e15ecbdcf7c2653c95d0edf05c115fc3
links:
- type: discovered-from
  target: sofa-186d64fbb89e9be00342b7dfa681b761
attachments: []
---

Independently found by the review of sofa-186d64fbb89e9be00342b7dfa681b761 (pull request #300) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/forge.py:forge_token (moved verbatim from src/sofa/implement.py:Worker.forge_token at base 76ff2d504bbe23aaaf3c40373d6bea0b71d69c2b)
scenario: The token file is swapped for a symlink or has its mode changed between path.stat() and path.read_text().
expected: The private-regular-file check inspects the same file object whose bytes are returned.
observed: stat() and read_text() resolve the path independently, so a swap between the two bypasses the is_file/is_symlink/owner/mode check for the bytes actually read; this behavior exists unchanged on main and this change neither introduced nor newly exposed it — it is filed as its own work item and must not hold this pull request.
evidence: forge.py forge_token body: `info = path.stat()` followed by `return path.read_text(encoding="utf-8").strip()` — two separate path resolutions; the moved body matches the base Worker.forge_token logic line for line.
suggested fix: Open the file once (os.open, with O_NOFOLLOW where available), fstat the opened fd, and read the bytes from the fd so the checked inode is the inode read.
