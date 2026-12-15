---
schema: 1
id: sofa-6fba6bcb0a661e3b3e929fc9855c16bc
title: 'check_sandbox: preflight bwrap, unshare and prlimit and report resolved tool
  paths'
type: task
created: '2026-12-15T06:33:58Z'
author: sofa
source: null
external_ref: sofa:task:sofa-6fba6bcb0a661e3b3e929fc9855c16bc
links:
- type: discovered-from
  target: sofa-hvok4yaplgap6dqy
- type: validates
  target: sofa-c9a9afdc56f8d36bf3546851b78acc5e
- type: validates
  target: sofa-fff4387a447d5e69c827d37dca3b555d
- type: validates
  target: sofa-038bb8000ed24ccbb17a94d3873f01c1
attachments: []
---

- sandbox_command checks bwrap only src/sofa/research.py:137-140.
- unshare src/sofa/research.py:142 and prlimit :211 never checked.
- Missing binary reaches subprocess.run as FileNotFoundError.
- Add static preflight: which bwrap, unshare, prlimit; Refused names missing tool.
- Report resolved paths; no probe execution needed for path answer.
- Cost: three shutil.which per check_sandbox; health/launch path only.
