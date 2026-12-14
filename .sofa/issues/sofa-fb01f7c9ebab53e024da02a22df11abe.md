---
schema: 1
id: sofa-fb01f7c9ebab53e024da02a22df11abe
title: 'Acceptance: C2'
type: chore
created: '2026-12-13T22:53:49Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-fb01f7c9ebab53e024da02a22df11abe
links: []
attachments: []
---

{"artifact":"tests/sofa/test_project_usage_metavar.py","check":"Fault injection: test adds actions.add_parser('probe-dummy') to built parser, re-derives metavar, asserts 'probe-dummy' present.","expected":"Derived metavar includes every registered subcommand; test red if metavar stays literal.","id":"C2","kind":"executable"}
