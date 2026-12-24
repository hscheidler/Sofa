---
schema: 1
id: sofa-x3tsjvaiyddffqzk
title: Document and align snapshot `revision` with the file contents actually scanned
type: chore
created: '2026-12-23T10:38:47Z'
author: sofa
source: null
external_ref: sofa:quality-review:abdd5d8cb46b335f0a68ab962fa2e01f
links:
- type: duplicates
  target: sofa-hhmfun4annbutnst
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component quality · component level
Location: src/sofa/quality.py:revision_of
Observed: The snapshot's content identity is a commit hash for a possibly dirty worktree, or a non-hash sentinel that review dedupe keys also use; two scans of the same "working-tree" revision are treated as the same content.
Expected: An identity that reflects the scanned bytes (e.g. commit plus dirty marker, or a content digest) and a documented meaning for the sentinel so consumers do not use it as a stable finding identity.
Evidence: revision_of: `rev = _git(repo, "rev-parse", "HEAD^{commit}"); if re.fullmatch(r"[a-f0-9]{40}", rev): return rev` else `return "working-tree"`. list_repo_files: `git -C <repo> ls-tree -r --name-only -z HEAD`. test_scan_writes_an_active_scan_status_for_status_reporting asserts `self.assertEqual(active["revision"], quality.revision_of(repo))`; ReviewHookupTests evidence lists `revision` as part of the filed issue metadata and finding-key dedupe.
Suggested change: Introduce a content-identity field (or revision + dirty flag) derived from the enumerated files, document "working-tree" as non-identity, and stop using that sentinel in finding keys.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_quality -v, plus a test that scans a repo with an uncommitted edit of an owned file and asserts the snapshot revision identity differs from the clean-HEAD scan.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

revision_of returns either a 40-hex HEAD commit or the literal magic string "working-tree", while list_repo_files enumerates only HEAD-tracked files (git ls-tree ... HEAD). Consumers treat `revision` as the identity of the scanned content (active scan record, review finding keys/dedupe, report and HTML headings), so a dirty worktree and a clean checkout share the sentinel value and cannot be distinguished, and untracked/edited content is not represented in the identity.
Finding key: snapshot-revision-vs-worktree
