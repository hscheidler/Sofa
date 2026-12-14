---
schema: 1
id: sofa-9b3a28c821dafdbade2c4e1dcb58662d
title: Default project argument to cwd for every project-scoped subcommand
type: task
created: '2026-12-13T14:15:51Z'
author: sofa
source: null
external_ref: sofa:task:sofa-9b3a28c821dafdbade2c4e1dcb58662d
links:
- type: parent-child
  target: sofa-3hkeqgpie6afulid
- type: validates
  target: sofa-60fdbf2a5cddb92c7018cde3dd0d26ad
- type: validates
  target: sofa-414275b87eb3bbbdcc84b16bd06a63f8
- type: validates
  target: sofa-8640e90f7870eb84cf59c98a37b12c32
- type: validates
  target: sofa-74a652332c290e63621ce83e18e8e749
- type: validates
  target: sofa-778763f7f950b6a7fd46d638b4a20576
- type: validates
  target: sofa-c744aa80f23e60d1f600f239ab796d20
- type: validates
  target: sofa-d1b3845c0cbda03cdf36de8c417a427e
- type: blocks
  target: sofa-65xboaqazf2xehgl
attachments: []
---

Edit src/sofa/project.py:182 init and :185-186 import-chufu-todo: replace required `project` with `nargs="?", default=Path(".")`, help `the project root (default: the current directory)`. Edit loop at :219-223: `cmd.add_argument("project", type=Path, nargs="?", default=Path("."), help="the project root (default: the current directory)")`; applies to launch, shutdown, status, _controller, _plan. Leave file :188, report :195, dashboard :206 and gateway untouched. Add tests/sofa/test_project_optional_arg.py mirroring the help-shape and sys.argv patterns at tests/sofa/test_dashboard.py:784-815 and :834-855; pin C0 reproduction as protected subprocess/argv test where runnable, else record environment failure. Must hold: omitted project reaches project_root(args.project, env) at :247; non-Git cwd still exits 1 with `sofa status: expected the root of a Git working tree`; explicit path behavior unchanged.
