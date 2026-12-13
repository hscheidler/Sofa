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
- type: validates
  target: sofa-8275ce4603c7eccc406c7dc0ab3f8663
- type: validates
  target: sofa-93c13408136d38150c83e254d58c7d2f
- type: validates
  target: sofa-02ad3581a6e98b4b6717f1e6365a0e90
- type: validates
  target: sofa-4f712b24057794f7b3d7d23421e7913e
- type: validates
  target: sofa-c3f6dbee55f9588431903492d6f055dd
- type: validates
  target: sofa-e2fcc7f8b297b4df1fd3a1c538aa5d7c
- type: validates
  target: sofa-0d5a8a2c6d3227a760288e933af5eb4d
- type: validates
  target: sofa-11449df34dc80f29cfdd2871de177a63
- type: validates
  target: sofa-748169722d91769ec181a1decd222a4f
- type: blocks
  target: sofa-d5bda8ca50c21227c0128780d0ebe0dc
attachments: []
---

In src/install/install.py: drop `import os` (:4, sole use os.replace at :169); change install(source, prefix, home=None) (:44) to install(source, prefix) and rewrite docstring :45-49 to drop 'then link bd and dolt' and the home paragraph; delete `link_tools(prefix, home)` call (:114); delete _note (:117-119), _version_key (:122-129) and link_tools (:131-172). Add NoToolLinkTest in tests/install/test_install.py: create temp home/.sofa/tools/{bd,dolt}/<ver>/{bd,dolt}, patch HOME to it, call installer.install(src, prefix), assert not (prefix/'bin/bd').exists() and not .is_symlink(), same for dolt, assert (prefix/'bin/sofa') exists mode 0755, and 'home' not in inspect.signature(installer.install).parameters. What must hold: no .sofa/tools lookup remains; two-arg contract retained; bunches unchanged otherwise.
