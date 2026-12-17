---
schema: 1
key: source-file--src_sofa_controller.py_Controller.maybe_fire_scheduled_reviews_silent_or_mvp_fallback_in_supplied_head_source_site_untouched_by_this_diff_
created: '2026-12-17T07:29:22Z'
expires: null
status: active
source:
- sofa-b7bd81221bdbfcbde951ae8d68cdaf6f
links: []
supersedes: []
---

{"created": "2026-12-17T07:29:22Z", "evidence": "Supplied head src/sofa/controller.py read during review; diff shows no hunk at the site; test inventory at bd46a43 scanned — no guard case exists for maybe_fire_scheduled_reviews profile resolution.", "expected": "One profile-resolution contract across the controller, or at minimum a pinned guard naming which contract holds at this site; no silent default of the class dc-10 removes.", "id": "scheduled-review-silent-mvp-default", "location": "src/sofa/controller.py, Controller.maybe_fire_scheduled_reviews (silent `or \"mvp\"` fallback in supplied head source; site untouched by this diff)", "observed": "Present in the supplied head source, untouched by the diff and outside the criterion's call site and expected clause; no case in the test inventory pins this site's profile resolution; the surface is not executed by any check.", "path": "src/sofa/controller.py, Controller.maybe_fire_scheduled_reviews (silent `or \"mvp\"` fallback in supplied head source; site untouched by this diff)", "revision": "0777bf7f9ea4153f0be02ca813470878e5a61318", "scenario": "A workflow template declaring neither profile nor planner reaches the scheduled-review path, which silently resolves \"mvp\" and sizes review workers under a profile the project never selected — while the concurrency_limits call site this change touched now refuses the same template, leaving the two controller profile-resolution rules disagreeing.", "severity": "minor", "source": "sofa-b7bd81221bdbfcbde951ae8d68cdaf6f"}
