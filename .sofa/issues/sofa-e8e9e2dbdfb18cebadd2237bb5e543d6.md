---
schema: 1
id: sofa-e8e9e2dbdfb18cebadd2237bb5e543d6
title: 'Log each publish push: refspec, lease base and outcome, and keep it on the
  item'
type: task
created: '2026-12-14T20:37:23Z'
author: sofa
source: null
external_ref: sofa:task:sofa-e8e9e2dbdfb18cebadd2237bb5e543d6
links:
- type: discovered-from
  target: sofa-zbnzckz7lkqg6d4r
- type: validates
  target: sofa-be17a2b07274d7c6f2e4d847bc18aa3a
- type: validates
  target: sofa-8217c05f197418c99d884419e5ee0fc5
- type: validates
  target: sofa-3b83508d3d8c76a49c178e75eeb5bd0d
attachments: []
---

push_branch and push_and_open run a silent force-with-lease push; neither records the refspec, the lease's expected remote tip, or the result. A reviewer holding only the item record therefore cannot tell whether a diverged task branch was published under a lease, deleted and recreated, or refused. Emit one step-log line per push with branch, refspec, expected remote sha (lease base), local head and exit/refused reason, and store the same small record at impl.publish so later review and rework rounds read it without the source bundle.

Shared cost: one log line per publish (two sites), no extra git call if the lease base is read from `git rev-parse origin/<branch>` already needed by the divergence item; otherwise one cheap local rev-parse. Not in a hot path.
