---
schema: 1
id: sofa-a7zvgqni6lm7bo32
title: 'File a work item: wrap the probe in subprocess.run(..., timeout=60) inside…'
type: chore
created: '2026-12-15T07:33:39Z'
author: sofa
source: null
external_ref: sofa:review-finding:3ef62d138dccdc5fc266e292c2f2ce171c4f3cd820e1dde87d09030bc90abfc0
links:
- type: discovered-from
  target: sofa-3b8159eeb2bcda1fa6bf77fed1840257
attachments: []
---

Independently found by the review of sofa-3b8159eeb2bcda1fa6bf77fed1840257 (pull request #185) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/install/install.py, install_gateway: subprocess.run([str(python), '-c', 'import litellm.proxy.proxy_server'], capture_output=True) (probe block, ~install.py:146-148 at head)
scenario: Operator runs the opt-in gateway install (install --gateway) with an existing or freshly created gateway venv whose python starts but hangs while importing litellm.proxy.proxy_server (slow/network filesystem, import-time deadlock, wedged interpreter).
expected: A subprocess used as a reachability probe is time-bounded like its sibling pip call (which uses timeout=1800): on timeout the probe treats the venv as not usable and installation proceeds to the bounded pip repair path or degrades with a stderr line.
observed: The probe subprocess.run has no timeout parameter; if the child import hangs, install_gateway and the whole install command hang indefinitely until the operator kills the process. Code is identical at base (0777bf7f) and head except the _note->_log rename on the surrounding lines; this change did not cause it.
evidence: Head install_gateway body read in the base..head diff hunk @@ -128,27 +132,27 @@ (only _log renames changed) and confirmed by the verification's direct read of head src/install/install.py; the pip call 8 lines below carries check=True, timeout=1800 while the probe carries neither; no test exercises install_gateway (network-dependent), so nothing bounds this call in CI either.
suggested fix: File a work item: wrap the probe in subprocess.run(..., timeout=60) inside try/except subprocess.TimeoutExpired (and OSError), treating timeout/failure as 'not installed' so the existing bounded pip repair path runs; do not fold into this pull request.
