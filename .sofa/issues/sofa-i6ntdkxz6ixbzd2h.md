---
schema: 1
id: sofa-i6ntdkxz6ixbzd2h
title: 'File as its own work item (not part of this pull request): in Worker.git or…'
type: chore
created: '2026-12-14T06:30:20Z'
author: sofa
source: null
external_ref: sofa:review-finding:e7cdd0466f188cf9b748d27689b8fcd4bd1dcc72a4e4cade331e21746825496c
links:
- type: discovered-from
  target: sofa-9c69aecfd5388a548a1c28382fe29ef4
attachments: []
---

Independently found by the review of sofa-9c69aecfd5388a548a1c28382fe29ef4 (pull request #129) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/implement.py Worker.git refusal raise (identical at base b0ad433f and head e364b32; the `% args[0]` format argument)
scenario: A future caller invokes Worker.git(cwd) with no command arguments; git exits 1 printing usage to stderr, rc != 0 reaches the raise path, and the format string evaluates args[0].
expected: A zero-argument call fails with the error-contract type Refused (or is rejected before the subprocess), so callers' `except Refused` handling and diagnostic text stay intact.
observed: IndexError: tuple index out of range raised from inside the Refused format expression, bypassing the Refused contract; the diagnostic message is never produced and the traceback points into the raise, not at the misuse.
evidence: Both revisions carry `raise Refused("git %s exited %s: %s" % (args[0], ...))` (base line shown as `-` in the diff; head form uses out[:200] but still args[0]). `git` with no subcommand exits 1 with usage on stderr. Every call site visible in the diff passes arguments; full caller enumeration was not possible from the supplied diff, so likelihood is judged from visible call sites.
suggested fix: File as its own work item (not part of this pull request): in Worker.git or git_ok, guard `if not args: raise Refused("git: no command given")` (or validate args before subprocess.run) so a zero-argument call fails with the contract error type instead of IndexError.
