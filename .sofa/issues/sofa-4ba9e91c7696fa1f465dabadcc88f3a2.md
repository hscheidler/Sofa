---
schema: 1
id: sofa-4ba9e91c7696fa1f465dabadcc88f3a2
title: Record requested and fetched research refs on the step run
type: task
created: '2026-12-14T11:53:05Z'
author: sofa
source: null
external_ref: sofa:task:sofa-4ba9e91c7696fa1f465dabadcc88f3a2
links:
- type: discovered-from
  target: sofa-poiefmsadjqbecbf
- type: validates
  target: sofa-617b2b770b0fec39ae9318b02fb4c84a
- type: validates
  target: sofa-cff7439ee4cdbd96e406969d5ea13e7a
- type: validates
  target: sofa-78089dafe2458d45c02c4dac100fb63e
attachments: []
---

Gap: a research step logs no ref set, so the prompt/fetch mismatch is invisible in the step's own output. After computing refs at runner.py:563, emit one step-log event naming the requested branch names and the fetched ones, so a later reader sees what the sandbox actually got without reading model narration.
