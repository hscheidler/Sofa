---
schema: 1
id: sofa-a847f4b5a85f293c9fbbd710bc2e56cc
title: 'Acceptance: K3'
type: chore
created: '2026-12-15T13:44:28Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-a847f4b5a85f293c9fbbd710bc2e56cc
links: []
attachments: []
---

{"artifact":"tests/sofa/test_controller_lifecycle.py:34-47","check":"python -m unittest tests.sofa.test_controller_lifecycle.BlockedStateTests.test_the_held_launch_lock_marks_a_launch_in_progress","expected":"green before and after; launching() still False on absent lock, True only while another process holds it","id":"K3","kind":"executable"}
