---
schema: 1
id: sofa-706c976fc432e6beebdcf47deaf5bfed
title: Add copyright header to project memory notes
type: task
created: '2026-12-18T06:53:54Z'
author: sofa
source: null
external_ref: sofa:task:sofa-706c976fc432e6beebdcf47deaf5bfed
links:
- type: parent-child
  target: sofa-tgcuvxf64jryyjr2
- type: blocks
  target: sofa-4vgr5c4u3pycgtd3
- type: blocks
  target: sofa-gsl7q3x2hlvghsv4
- type: blocks
  target: sofa-hdrqgpag5tgjnhct
attachments: []
---

Insert `<!-- Copyright (C) 2026 Hannes Scheidler; SPDX-License-Identifier: Apache-2.0 -->` after closing frontmatter `---` in 44 .sofa/memory/*.md, never above opening `---`. tests/sofa/test_memory_graph.py requires `lines[0].strip() == '---'`; comments in body keep YAML frontmatter parse unchanged. .gitattributes marks `.sofa/**` -text; keep LF. These 44 files are inside C2 452-file set.
