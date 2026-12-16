---
schema: 1
id: sofa-1aabd5900de4a1bd255f0aeb5f253fb1
title: Package-root map helper and inspect_source description
type: task
created: '2026-12-15T11:28:54Z'
author: sofa
source: null
external_ref: sofa:task:sofa-1aabd5900de4a1bd255f0aeb5f253fb1
links:
- type: parent-child
  target: sofa-r2te5afinngtobey
- type: validates
  target: sofa-979939dad9ac60359268782f1af7cb5e
- type: validates
  target: sofa-f74a473d874b9fdc64d53774cd040081
attachments: []
---

Add project_brief(tree, revision, cap=4096) to src/sofa/research.py: run git --git-dir <tree common dir> ls-tree -r --name-only <revision> (same env pattern as snapshot, src/sofa/research.py:283-292), select dirs holding __init__.py under src/ as package roots (src/diwan, src/ottoman, src/sofa), add config/skills/{process,review,smell}, cap output at 4096 bytes with a truncation marker line, roots first. Return '' when the git call fails or yields nothing, never raise. Rewrite INSPECT description (src/sofa/research.py:28-40) to state: command runs as /bin/sh -c, multiline and heredoc strings are valid shell input, tool-call markup is refused before execution (src/sofa/gateway.py:27,475), and keep every token tests/sofa/test_research.py:268-300 already requires. Do not touch inspect() argv. Invariant: no parser change at src/sofa/research.py:345. Add test_inspect_documents_shell_form to tests/sofa/test_runner.py asserting the new description sentences.
