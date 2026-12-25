---
schema: 1
id: sofa-6cc1d2ada1d287c1c272e98f016be4ea
title: Daily-budget reset is encoded in a reason string and parse failures are indistinguishable
  from non-budget 429s
type: task
created: '2026-12-23T16:34:27Z'
author: sofa
source: null
external_ref: sofa:task:sofa-6cc1d2ada1d287c1c272e98f016be4ea
links:
- type: parent-child
  target: sofa-4knxez4jm3a7tcxv
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component gateway · function level
Location: src/sofa/gateway.py:daily_budget_reset
Observed: A 429 body whose provider_specific_fields metadata is missing/renamed yields None and is handled as a non-budget 429; the only copy of the reset epoch is a substring of a display string.
Expected: The reset instant is carried as a typed value (epoch) in structured deferral state; the prose is display-only. Parse failure of a 429 body that is otherwise identifiable as a free-tier limit is surfaced/diagnosed, not collapsed into the 'other 429' default.
Evidence: `except (AttributeError, KeyError, TypeError, ValueError, OSError): return None` returning the same None that the docstring gives for 'any other 429'; daily_budget_reason builds `'... resets ' + strftime('%Y-%m-%dT%H:%M:%SZ')` and reset_in_reason recovers it with `re.search(r'resets (\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)Z\b', reason)` plus datetime.strptime.
Suggested change: Introduce a typed result for daily_budget_reset (e.g. a small object/dataclass with kind = 'daily_budget' | 'other_429' | 'unparsed' and reset_epoch), store reset_epoch alongside the deferral reason in the ledger/run record, have reset_in_reason read that field, and keep daily_budget_reason as pure presentation.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Round-trip test over a range of epochs: reset_in_reason(daily_budget_reason(t)) == t; mutation test that changes the 'resets ' wording and asserts the reset tests go red; unit test with a daily-limit 429 body missing metadata asserting a diagnosable outcome instead of None. Run `python -m unittest tests.sofa.test_gateway_local_json` and the new budget-reset test.
Affected paths: src/sofa/gateway.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The reset instant is written into human-readable prose by daily_budget_reason and recovered by a regex in reset_in_reason, so the format string is the only contract between writer and parser. Separately, daily_budget_reset returns None both for 'this 429 is not a free-tier daily budget' and for any malformed or missing error body, because the broad `except (...) : return None` swallows parse failures. A body-shape drift then causes an exhausted daily budget to be treated as an ordinary 429 (retry/fallback instead of pause), and a wording change in daily_budget_reason silently breaks reset_in_reason so a deferral never clears.
Finding key: budget-reset-prose-roundtrip

Pinned intake evidence: {"expected":"The reset instant is carried as a typed value (epoch) in structured deferral state; the prose is display-only. Parse failure of a 429 body that is otherwise identifiable as a free-tier limit is surfaced/diagnosed, not collapsed into the 'other 429' default.","location":"src/sofa/gateway.py:daily_budget_reset","observed":"A 429 body whose provider_specific_fields metadata is missing/renamed yields None and is handled as a non-budget 429; the only copy of the reset epoch is a substring of a display string.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"The reset instant is written into human-readable prose by daily_budget_reason and recovered by a regex in reset_in_reason, so the format string is the only contract between writer and parser. Separately, daily_budget_reset returns None both for 'this 429 is not a free-tier daily budget' and for any malformed or missing error body, because the broad `except (...) : return None` swallows parse failures. A body-shape drift then causes an exhausted daily budget to be treated as an ordinary 429 (retry/fallback instead of pause), and a wording change in daily_budget_reason silently breaks reset_in_reason so a deferral never clears.","sensor":"Round-trip test over a range of epochs: reset_in_reason(daily_budget_reason(t)) == t; mutation test that changes the 'resets ' wording and asserts the reset tests go red; unit test with a daily-limit 429 body missing metadata asserting a diagnosable outcome instead of None. Run `python -m unittest tests.sofa.test_gateway_local_json` and the new budget-reset test."}
