---
schema: 1
id: sofa-d1bab6d1cc03bbf32d3f1809176d8d6e
title: Make the usage metavar truthful for every registered subcommand
type: task
created: '2026-12-14T03:23:27Z'
author: sofa
source: null
external_ref: sofa:task:sofa-d1bab6d1cc03bbf32d3f1809176d8d6e
links:
- type: parent-child
  target: sofa-3bm3y4vv4pjzwvv5
- type: validates
  target: sofa-4729b68df713cbcb5bbdcb3142e0407f
- type: validates
  target: sofa-b99f00b6c473b047a777bf0848870f4c
- type: blocks
  target: sofa-6jvw7zxzbatxo4bc
attachments: []
---

Edit src/sofa/project.py main() add_subparsers metavar (currently lines 179-180, literal '{init,import-chufu-todo,file,report,dashboard,launch,shutdown,status,gateway}'). First check whether `actions.add_parser("list"` exists in this tree: at /source 9aa84a4 grep returns zero hits, so `list` is registered nowhere here. If absent, add a minimal `list` subparser beside the other add_parser calls (help text, no arguments beyond what the listing needs) and dispatch it, so the metavar token names a real command. Then append `,list` to the metavar literal tail and leave the head fragment '{init,import-chufu-todo,file,report,dashboard,' byte-identical. Do not touch any other subparser, argument, docstring or help wording. Invariant after: `sofa --help` usage braces name exactly the registered subcommands, including list; `sofa dashboard --help` output unchanged.
