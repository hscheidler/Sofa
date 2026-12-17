---
schema: 1
id: sofa-d939d08d88bf5e2fb4ea92b6e54f71ed
title: Guard empty argv in Worker.git so misuse raises Refused
type: task
created: '2026-12-14T17:51:24Z'
author: sofa
source: null
external_ref: sofa:task:sofa-d939d08d88bf5e2fb4ea92b6e54f71ed
links:
- type: parent-child
  target: sofa-i6ntdkxz6ixbzd2h
attachments: []
---

Edit src/sofa/implement.py:600 Worker.git only. Add as first statement `if not args: raise Refused("git: no command given")` before the subprocess.run call at :601-602. Leave git argv (`-c core.hooksPath=/dev/null`, `-c commit.gpgSign=false`, `-C cwd`, `*args`) unchanged; leave the rc!=0 message at :604 unchanged (`args[0]` then safe); do not edit any of the 32 `.git(` sites in src/sofa/implement.py or 14 in src/sofa/promote.py; do not move or edit Refused (src/diwan/__init__.py:14). The reproduction test tests/sofa/test_worker_git_no_args.py is protected: do not create, edit, or delete it; it already exists on branch sofa/task-sofa-i6ntdkxz6ixbzd2h and fails at base with IndexError. Zero-arg Worker.git must raise Refused with no subprocess spawned; every current call site keeps its previous behavior. Run the full unfiltered suite on the task head: it must be green (baseline 790 pass / 1 error). Item branch head object 2663395 not fetchable in the /source checkout (git cat-file failed), so obtain the branch worktree from the runner before editing.
