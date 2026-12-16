---
schema: 1
id: sofa-eeb9f26bf26ec2fd2b5afe55096f8789
title: 'Acceptance: C2'
type: chore
created: '2026-12-16T04:07:59Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-eeb9f26bf26ec2fd2b5afe55096f8789
links: []
attachments: []
---

{"artifact":"tests/sofa/test_citation_gate.py","check":"grep -c \"'tree'\" tests/sofa/test_citation_gate.py shows at least one call passing no tree= keyword, and grep -n bound_tree tests/sofa/test_citation_gate.py is non-empty","expected":"Suite holds a snapshot bound on pin (and one on ctx) with no explicit keyword; zero such calls today, so the unexecuted surface stays unpinned.","id":"C2","kind":"executable"}
