---
schema: 1
id: sofa-f3a05307becace81fd7c8ed51bd02538
title: Planning classify park path uses raise_gate
type: task
created: '2026-12-13T14:20:21Z'
author: sofa
source: null
external_ref: sofa:task:sofa-f3a05307becace81fd7c8ed51bd02538
links:
- type: parent-child
  target: sofa-z44uaorgrpg3vokw
- type: validates
  target: sofa-88fe56c36091a00cc97b0b595402cee5
- type: blocks
  target: sofa-a07d881886bc2d516e38b78e4adc4b9f
- type: blocks
  target: sofa-n2owahvdrrgw7kdi
attachments: []
---

planning.py:673 open_decision call replaced by gates.raise_gate. Classify restate park planning.py:647-652 kept: answered question parks, no gate. Unresolved only-person classification question opens exactly one gate with only_person line. Do not alter dedupe route in config/process/process.sofa.yaml:239-240.
