---
schema: 1
id: sofa-987fbfefa2ecbe5128ddbb57871c4e44
title: Add parser-behaviour tests and run gates
type: task
created: '2026-12-14T12:07:34Z'
author: sofa
source: null
external_ref: sofa:task:sofa-987fbfefa2ecbe5128ddbb57871c4e44
links:
- type: parent-child
  target: sofa-z6pbolyd2alqscfp
- type: validates
  target: sofa-77825ed64f59254cf4d41dc165b24e29
- type: validates
  target: sofa-215e9ddad22ca7a566c7a117b00988db
- type: validates
  target: sofa-8d048901e02ec52c4ff153b438d2c96b
- type: blocks
  target: sofa-54b8ee6313db7ccf802aa4b49075add1
attachments: []
---

Add tests/sofa/test_project_arguments.py pinning build_parser() parsed values for all subcommands and subprocess --help for init/import-chufu-todo/file/report/dashboard/launch. Then run ruff, mypy and full unfiltered unittest suite; fix any diagnostic on the candidate revision.
