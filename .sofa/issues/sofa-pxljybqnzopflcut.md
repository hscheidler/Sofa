---
schema: 1
id: sofa-pxljybqnzopflcut
title: 'Separate item: run checks with start_new_session=True and on TimeoutExpired…'
type: chore
created: '2026-12-13T22:46:42Z'
author: sofa
source: null
external_ref: sofa:review-finding:b9e9cc824cae2060a6232cb3df5d5153d7ea8ab2ab1cbfeda6efa36e8b3c3f2f
links:
- type: discovered-from
  target: sofa-c0465ca47568594345d8f5f8493c79b3
attachments: []
---

Independently found by the review of sofa-c0465ca47568594345d8f5f8493c79b3 (pull request #112) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/checks.py:63-67 (_subprocess, pre-existing; reused unchanged as run_criteria's default executor)
scenario: A check that outlives its timeout and whose command is not exec-replaced by the shell (a compound command such as 'a; b', or any command that forks) — subprocess.run raises TimeoutExpired and kills only the direct 'sh -c' child.
expected: When a check is recorded not-run for timeout, every process started for it is terminated, leaving nothing running in the sandbox tree afterwards.
observed: The timeout path of subprocess.run signals the direct child only; shell grandchildren keep running after run_criteria records status=not-run with exit 124, consuming CPU and potentially holding files in the tree for later criteria.
evidence: Guard-quoted executor lines src/sofa/checks.py:64 'subprocess.run(command, cwd=tree, shell=True,' and :67 'timeout=timeout)' — plain subprocess.run with no start_new_session or process-group handling; the same executor backed run() on base b0ad433, so the leak predates this change; tests.sofa.test_reaper shows orphaned-grandchild handling exists only for the controller path, not for checks.
suggested fix: Separate item: run checks with start_new_session=True and on TimeoutExpired kill the process group (os.killpg) before recording, or route check execution through the existing reaper. Must not hold this PR: the task mandates reusing _subprocess and the change adds no new leak.
