---
schema: 1
id: sofa-3hkeqgpie6afulid
title: make <project> parameter optional
type: chore
created: '2026-12-13T09:32:09Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

commands like "sofa launch ." or "sofa report ." can assume the current folder as the <project> parameter if it is ommitted on the command line.
That makes "sofa report" a valid command equivalent to "sofa report ." and so on for all sofa commands
