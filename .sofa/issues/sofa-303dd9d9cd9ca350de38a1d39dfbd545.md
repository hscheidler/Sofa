---
schema: 1
id: sofa-303dd9d9cd9ca350de38a1d39dfbd545
title: Re-pin trackers and audit open-only claims
type: task
created: '2026-12-14T15:53:05Z'
author: sofa
source: null
external_ref: sofa:task:sofa-303dd9d9cd9ca350de38a1d39dfbd545
links:
- type: parent-child
  target: sofa-zzwrup3sazkfkpm3
- type: validates
  target: sofa-59e099cf9f7a35618f942dfc232bef93
- type: validates
  target: sofa-54d21f832cee7a1bc093e48eecfa7471
- type: validates
  target: sofa-89d1f27e5735dc64c41b46a95c789560
- type: validates
  target: sofa-1c23d70b00015a5095b7f86f22c16e07
- type: blocks
  target: sofa-03998eebcc38e79a5462e84d7c92c130
attachments: []
---

Dedupe work in this item duplicates a later intended change: none — record that no overlap with sofa-7yxswncpy6ufu2ft (search filters) is intended. Re-run the existing pins: tests/sofa/test_shortlist_guards.py TrackerSearchGuards pins limit=8, cap=800, key set {id,title,description} (tests/sofa/test_shortlist_guards.py:57-68); tests/sofa/test_runner.py test_dedupe_can_search_the_tracker_but_only_name_issues_it_was_shown pins the same shape and _shown behaviour (tests/sofa/test_runner.py:1231-1245). Do not edit those two tests. Then `grep -rn 'open issues' src/sofa` and confirm no tool prose or step prompt still claims the pool is open-only (src/sofa/search text and src/sofa/gateway.py:538 are the only hits at plan time). Run c3, c4, c5, c7.
