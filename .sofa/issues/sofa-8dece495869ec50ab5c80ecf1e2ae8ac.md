---
schema: 1
id: sofa-8dece495869ec50ab5c80ecf1e2ae8ac
title: 'Acceptance: c1-transient-backoff'
type: chore
created: '2026-12-12T23:51:25Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-8dece495869ec50ab5c80ecf1e2ae8ac
links: []
attachments: []
---

{"artifact":"tests/sofa/test_failure_policy.py (absent; write before implementation, must fail against a5095af)","check":"tests/sofa/test_failure_policy.py: decide(error_class='transient', retry={max:3,delays:[60,300]}) returns action retry, delay_seconds 60, no model/budget override (requirement 458; src/sofa/profile.py:336-339)","expected":"cause transient, action backoff, delay from profile, retry counter unchanged","id":"c1-transient-backoff","kind":"executable"}
