---
schema: 1
id: sofa-6e92e9bbf2f39b67f8cccefa5f609198
title: Pin env-prefixed python -c executed recording and prose refusal in guard file
type: task
created: '2026-12-21T07:36:54Z'
author: sofa
source: null
external_ref: sofa:task:sofa-6e92e9bbf2f39b67f8cccefa5f609198
links:
- type: parent-child
  target: sofa-fzdmhdxk374vjhmz
- type: blocks
  target: sofa-3d34d20d50760e52fd6820f1904f3877
attachments: []
---

Add cases to tests/sofa/test_criterion_checks_guard.py in a new class: an executable criterion shaped `PYTHONPATH=src python -c 'assert 1'` (execute injected stub or real tempfile tree) records status executed with exit and output; the prose control `PROSE = "Confirm by hand that the marker file exists."` stays not-run with reason and never calls execute. Green at this head because `_is_shell_command` already accepts the shape; the case pins acceptance so a future `_SHELL_SYNTAX`/`_COMMANDS`/punctuation edit that reclassifies -c commands as prose reds by name. Do not modify tests/sofa/test_criterion_checks.py (bound acceptance file) or the existing classes; keep the 7-key record assertions.
