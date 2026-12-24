---
schema: 1
id: sofa-gyjjmjqj7naxibmh
title: tracker_for() assumes context['_shown'] exists but only checks '_pool'
type: chore
created: '2026-12-20T04:25:41Z'
author: sofa
source: null
external_ref: sofa:quality-review:313523a9922c6ada55ecc8be17e04fdd
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component runner · component level
Location: src/sofa/runner.py:tracker_for
Observed: Partial context causes an incidental KeyError inside search rather than a documented refusal or a usable default.
Expected: The tracker contract requires both keys explicitly (clear error) or creates `_shown` so callers cannot half-supply the context.
Evidence: `if "_pool" not in context: return None`; later both branches do `context["_shown"].update(...)`; there is no `_shown` check or initialization. The docstring only says every result is recorded in context['_shown'].
Suggested change: Either `if "_shown" not in context: raise ValueError(...)` at factory time, or `shown = context.setdefault("_shown", set())` and use it in search.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add/extend tests/sofa/test_research_search_filters.py: tracker = tracker_for({"_pool": []}); tracker("x") should either raise a defined argument error or return an empty SearchResults, not KeyError.
Affected paths: src/sofa/runner.py, tests/sofa/test_research_search_filters.py
Heatmap context: component score 0.0 (status provisional, coverage 0.0737)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

A planning/research consumer builds a tracker via tracker_for(context) and calls the returned search function. The factory returns None only when `_pool` is absent, but every search branch mutates `context['_shown']` without creating or validating it. A caller that supplies `_pool` but not `_shown` gets a KeyError on the first search, not a clear contract failure. Expected: tracker_for either requires and validates `_shown` up front or initializes it with setdefault.
Finding key: tracker-shown-context
