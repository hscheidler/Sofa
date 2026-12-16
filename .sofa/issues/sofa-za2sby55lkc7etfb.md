---
schema: 1
id: sofa-za2sby55lkc7etfb
title: 'File a work item: wrap the probe subprocess.run in try/except OSError, log
  via…'
type: chore
created: '2026-12-15T07:33:52Z'
author: sofa
source: null
external_ref: sofa:review-finding:b3510405105592d5959693ddc34c7abf9fe3e7482a9cda6336d233ed8b1b0f69
links:
- type: discovered-from
  target: sofa-3b8159eeb2bcda1fa6bf77fed1840257
attachments: []
---

Independently found by the review of sofa-3b8159eeb2bcda1fa6bf77fed1840257 (pull request #185) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/install/install.py, install_gateway: same probe subprocess.run call (~install.py:146-148 at head)
scenario: Operator runs install --gateway; the gateway venv's bin/python exists as a file (so the is_file() recreate branch is skipped) but cannot be executed (bad permissions, wrong-arch binary from a botched partial venv) or the interpreter disappears between the is_file() check and the spawn (concurrent cleanup); subprocess.run raises OSError (FileNotFoundError/PermissionError).
expected: Per the module's own degradation contract stated in the _log docstring ('a skip never aborts the install') and the sibling except OSError handlers, a gateway-environment problem is logged to stderr and install_gateway returns None so the rest of the install completes.
observed: The probe call sits outside any try block, so the OSError propagates out of install_gateway and install(), aborting the whole install with a traceback after files were already copied — exactly the failure the surrounding code is written to avoid. Identical at base 0777bf7f; only the logger name on neighboring lines changed in this diff.
evidence: Head install_gateway body in the base..head diff hunk @@ -128,27 +132,27 @@: the two guarded regions (venv creation, pip install) catch OSError, the probe between them does not; _log docstring line 'a skip never aborts the install' (install.py:123) states the intended contract; no executed test covers install_gateway (test inventory holds only ExistingArtifactsTest, InstallTests, NoToolLinkTest for tests.install).
suggested fix: File a work item: wrap the probe subprocess.run in try/except OSError, log via _log and return None (or fall through to the pip repair path) so a non-executable venv python degrades like every other gateway failure; do not fold into this pull request.
