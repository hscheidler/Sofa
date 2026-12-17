---
schema: 1
id: sofa-wop32zb54sngsuhs
title: 'File as its own work item with one recorded check: read self.git''s body at…'
type: chore
created: '2026-12-15T18:04:25Z'
author: sofa
source: null
external_ref: sofa:review-finding:2d6233a31dc50c862fc17a3dac8d3be371461db85131545ee0c9446d02f4c49a
links:
- type: discovered-from
  target: sofa-19b9ff66534553daf4bda144683af10a
- type: blocks
  target: sofa-g6msvgtp5da6biob
attachments: []
---

Independently found by the review of sofa-19b9ff66534553daf4bda144683af10a (pull request #251) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/implement.py:628-634 (self.git Refused raise site), observed via src/sofa/implement.py:975 context
scenario: A caller pairs test_inventory(tree) with test_inventory_revision(tree) to store a stamped snapshot in an environment where the git invocation fails outside the refusal channel (e.g., git binary absent → OSError, or a hung/timed-out git → SubprocessError); the paired collector degrades to its sentinel while the stamp call raises instead of returning ''
expected: Per the docstring rationale ('an inventory can legitimately be collected outside version control') and the paired-caller pattern, stamp collection in a degraded environment degrades to the '' sentinel exactly as the refusal case does
observed: Not observed in any run — hypothesis from static reading: the new method catches only Refused; the supplied material does not show self.git's body, so it is unconfirmed whether OSError/SubprocessError can escape it; if they can, that surface is a pre-existing property of the shared git helper affecting all its call sites, not something this change introduced, and this PR must not be held for it
evidence: Diff hunk @@ -975,6 +975,19 shows the new method's single `except Refused` directly below the adjacent collector's `except (OSError, subprocess.SubprocessError): return []`; task description anchors the non-repo contract on Refused at 628-634; no executed check exercised a non-Refused failure on this path (suite 1039/1039 green)
suggested fix: File as its own work item with one recorded check: read self.git's body at src/sofa/implement.py:628-634 to determine whether it converts OSError/SubprocessError into Refused; if it does, close the item as not-applicable; if it does not, decide there whether the shared helper (all call sites) or the stamp caller should degrade, rather than widening the catch in this pull request
