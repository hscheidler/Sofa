---
schema: 1
id: sofa-ago34djpxhibtooz
title: 'Process review: repeated referee loop for sofa-824ae5c73bf26b6db733a95738e07d5e'
type: task
created: '2026-12-24T01:59:36Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

A task returned to the referee with essentially the same question after its previous decision, so the loop did not progress.

Task: sofa-824ae5c73bf26b6db733a95738e07d5e — Add decision-record admission rule and run full suite
Resume cursor: implement
Repeated question: correction_limit | implement | correction limit 4 reached: check-build failed: unit-tests: error: test_nonempty_args_keep_the_git_argv_and_rc_refusal_format (tests.sofa.test_worker_git_guard.workergitguardtests.test_nonempty_args_keep_the_git_argv_and_rc_refusal_format) | attributeerror: 'nonetype' object has no attribute '_forbid_force_push' | error: test_file_not_found_error_becomes_refused (tests.sofa.test_worker_git_spawn_failure.spawnfailurerefusal.test_file_not_found_e
Last failure: Correction limit 4 reached: check-build failed: unit-tests: ERROR: test_nonempty_args_keep_the_git_argv_and_rc_refusal_format (tests.sofa.test_worker_git_guard.WorkerGitGuardTests.test_nonempty_args_keep_the_git_argv_and_rc_refusal_format) | AttributeError: 'NoneType' object has no attribute '_forbid_force_push' | ERROR: test_file_not_found_error_becomes_refused (tests.sofa.test_worker_git_spawn_failure.SpawnFailureRefusal.test_file_not_found_e

Review why this loop occurred and fix the process so it cannot repeat. Do not make a decision on the original task.
