---
schema: 1
id: sofa-3b8159eeb2bcda1fa6bf77fed1840257
title: Delete link_tools from install.py and pin 'no tool links'
type: task
created: '2026-12-13T07:54:43Z'
author: sofa
source: null
external_ref: sofa:task:sofa-3b8159eeb2bcda1fa6bf77fed1840257
links:
- type: parent-child
  target: sofa-7eujmtjv5n4wifvz
- type: blocks
  target: sofa-d5bda8ca50c21227c0128780d0ebe0dc
attachments: []
---

In src/install/install.py: drop `import os` (:4, sole use os.replace at :169); change install(source, prefix, home=None) (:44) to install(source, prefix) and rewrite docstring :45-49 to drop 'then link bd and dolt' and the home paragraph; delete `link_tools(prefix, home)` call (:114); delete _note (:117-119), _version_key (:122-129) and link_tools (:131-172). Add NoToolLinkTest in tests/install/test_install.py: create temp home/.sofa/tools/{bd,dolt}/<ver>/{bd,dolt}, patch HOME to it, call installer.install(src, prefix), assert not (prefix/'bin/bd').exists() and not .is_symlink(), same for dolt, assert (prefix/'bin/sofa') exists mode 0755, and 'home' not in inspect.signature(installer.install).parameters. What must hold: no .sofa/tools lookup remains; two-arg contract retained; bunches unchanged otherwise.
