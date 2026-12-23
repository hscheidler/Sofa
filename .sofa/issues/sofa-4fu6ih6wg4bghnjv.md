---
schema: 1
id: sofa-4fu6ih6wg4bghnjv
title: Source docstrings are frozen by a protected prose test with no pointer from
  gateway.py
type: chore
created: '2026-12-22T23:37:51Z'
author: sofa
source: null
external_ref: sofa:quality-review:4b372ca1e0d5f43e79e1f070b09c1cda
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component gateway · component level
Location: tests/sofa/test_gateway_contract_text_guard.py:GatewayContractTextGuard.test_gateway_contract_text_names_tokens_not_bytes
Observed: The contract is expressed as frozen prose in a protected test; the source states neither which phrases are pinned nor which guard enforces them, and the assertion depends on source layout (the `+ 3` triple-quote offset and the assumption the first quotes after `def _window_size(` open the docstring).
Expected: Either the guard asserts the behavioural contract (e.g. token_estimate/_window_size results) rather than prose slices, or gateway.py names the frozen phrases and the guarding test next to the docstring so a doc edit is an informed one.
Evidence: The test reads src/sofa/gateway.py as text, asserts STALE_BYTES_CLAIM = "ledger books `max_input` in bytes" is absent from the whole file and from stripped comment bodies, then slices the `_window_size` docstring via `start = text.index("def _window_size("); first = text.index('"""', start); second = text.index('"""', first + 3)` and requires "token estimate" inside; its docstring says "Written from the done criterion, not from a snapshot of current output. Part of the protected set: implementers may not edit it." The BYTES_PER_TOKEN alias comment in gateway.py states a revert of the record above the divisor "turns the calibration guard's own case red", i.e. the file already knows wording is checked but never names the check.
Suggested change: Add a short note in the `_window_size`/token-policy comment block naming the protected guard and the phrase it requires (and the forbidden bytes claim), and replace the index arithmetic with a `text.split('def _window_size(', 1)[1].split('"""')[1]` style extraction or assert on token_estimate behaviour so the check does not depend on quote offsets.
Impact: low · Effort: s · Confidence: medium
Check/sensor: `python -m unittest tests.sofa.test_gateway_contract_text_guard`; experiment: reword the `_window_size` docstring without the phrase "token estimate" and confirm the guard's failure message points at the docstring contract rather than an offset.
Affected paths: src/sofa/gateway.py, tests/sofa/test_gateway_contract_text_guard.py
Heatmap context: component score 30.4 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

A protected guard asserts prose properties of gateway.py (a forbidden phrase must appear nowhere in the file, and the `_window_size` docstring must contain "token estimate"). Nothing in gateway.py tells a maintainer that its comment/docstring wording is load-bearing, so a routine wording edit or a re-wrap that drops the phrase turns the protected test red with no visible cue in the edited file. Related prose in gateway.py already claims further guards scan the whole file, which makes the coupling real but undocumented at the source.
Finding key: gateway-contract-text-guard-frozen-prose
