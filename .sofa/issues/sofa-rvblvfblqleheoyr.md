---
schema: 1
id: sofa-rvblvfblqleheoyr
title: 'File as its own hardening item: bound the post-kill drain…'
type: chore
created: '2026-12-15T07:55:42Z'
author: sofa
source: null
external_ref: sofa:review-finding:63b61b777b00aea48f24019992dd21e130d5b1fd7744f8f27a72e1f42f95c0a5
links:
- type: discovered-from
  target: sofa-141b0b574326c586eca1f053bcf362d2
- type: blocks
  target: sofa-rpxih3ljxzsumdrh
attachments: []
---

Independently found by the review of sofa-141b0b574326c586eca1f053bcf362d2 (pull request #164) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/checks.py:77-81 (timeout path: killpg then second communicate())
scenario: On timeout, a group member is uninterruptible (stuck in D-state on a hung mount) or escaped the group by calling setsid()/double-forking (a daemonizing check command) while still holding the captured stdout/stderr pipes. killpg either cannot reach the escapee (different session) or the queued SIGKILL never completes for the D-state member, so pipe EOF never arrives.
expected: After the timeout the runner should return promptly regardless of stragglers: the drain step after the group kill should itself be time-bounded, matching the change's own promise measured in c1 (run() returns ~1 s at a 1 s timeout).
observed: The post-kill `p.communicate()` (checks.py:81) has no timeout: if the pipes stay open because an escapee or an uninterruptible member holds them, run() blocks indefinitely after the kill, the exact held-pipes hang the change narrows (base subprocess.run had the identical unbounded drain; the change reduces the population of holders but leaves the blocking drain itself unbounded). A /dev/null-redirecting command avoids it (as the new test does), a pipe-holding escapee does not.
evidence: Diff: the second communicate() call carries no timeout argument and no fallback; the new test's own comment records that pipe-holding orphans block the scan and works around it by redirecting to /dev/null. No executed reproduction exists; no pinned check command currently daemonizes or setsids, so the full suite cannot contradict it.
suggested fix: File as its own hardening item: bound the post-kill drain (p.communicate(timeout=<short grace>) with a fallback kill/abandon of the Popen), optionally also kill stragglers by scanning the group before the drain, and record the deciding reproduction (a setsid escapee holding the pipes) before rating it higher than minor.
