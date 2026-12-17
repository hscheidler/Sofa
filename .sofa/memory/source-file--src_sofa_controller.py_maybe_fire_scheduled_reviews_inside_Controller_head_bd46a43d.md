---
schema: 1
key: source-file--src_sofa_controller.py_maybe_fire_scheduled_reviews_inside_Controller_head_bd46a43d
created: '2026-12-17T07:29:22Z'
expires: null
status: active
source:
- sofa-b7bd81221bdbfcbde951ae8d68cdaf6f
links: []
supersedes: []
---

{"created": "2026-12-17T07:29:22Z", "evidence": "Verify record not_verified entry at head bd46a43d: 'Silent `or \"mvp\"` fallback remains in maybe_fire_scheduled_reviews (src/sofa/controller.py, head source, inside Controller). Pre-existing, untouched by diff, outside criterion site :127 and outside criterion expected clause.' Recorded after a read of the head source; reachability of a bare template at that site was not established, hence likelihood unknown and severity unknown rather than a speculative rating.", "expected": "The bare-template case is refused the way profile_name refuses it (ValueError naming profile), not defaulted to mvp.", "id": "scheduled-review-mvp-fallback", "location": "src/sofa/controller.py, maybe_fire_scheduled_reviews (inside Controller), head bd46a43d", "observed": "The silent `or \"mvp\"` fallback remains at that site in the supplied head source; the diff does not touch it and criterion dc-10 names only the concurrency_limits call site (:127), so this change neither caused nor newly exposed it.", "path": "src/sofa/controller.py, maybe_fire_scheduled_reviews (inside Controller), head bd46a43d", "revision": "0777bf7f9ea4153f0be02ca813470878e5a61318", "scenario": "A workflow template reaching the scheduled-review hook that declares neither profile nor planner silently resolves 'mvp', so a scheduled review runs under a profile the project never selected — the same wrong-profile class this change refuses at concurrency_limits, leaving the two resolution sites on different rules.", "severity": "unknown", "source": "sofa-b7bd81221bdbfcbde951ae8d68cdaf6f"}
