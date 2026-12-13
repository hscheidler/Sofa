---
schema: 1
id: sofa-wkliv32a26dkcr2z
title: context_tokens is a token window but is compared to a byte count
type: chore
created: '2026-12-13T08:48:34Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# context_tokens is a token window but is compared to a byte count

`config/models/planner-timing.json` declares `context_tokens` as the alias's context window, in tokens —
e.g. `deepseek/deepseek-v4.1-flash-1017: 131072` (its 128k-token window), `project_config.context_tokens`
docstrings say "the alias's declared context window". But `gateway._completion` compares it to `bound`, which
is a **byte** count:

    bound = sum(len((m["content"] if source is None else json.dumps(m)).encode()) + 64 for m in messages) + 64
    if bound + (output or 0) > threshold: compact/resize

and passes that same byte count to `ledger.begin_request(run, route, bound, output)` as `max_input` (which the
ledger reads as tokens: `max_input * units(input_rate)` for the cost reserve, and `input_tokens > max_input`
to detect an oversized reply). So the effective window is ~4x too small, and the reserve over-books ~4x.

Symptom: a step whose work-item prompt is large fails `context threshold reached` on the *first* research
round, because the protected prompt cannot be reduced and `131072 - 32768(output)` leaves almost nothing.
Observed:
- `internal-defect.classify` for sofa-wvejdyd2uev: first request msg[1] (skill + work item + reproduction)
  was **84364 bytes**; the round overflowed and compaction could not fit it.
- `internal-defect.define-done` for sofa-wrtn4bvemhq: same, before the reasoning-strip fix.
These are real items with rich descriptions/reproduction records, not malformed output.

Fix: compare tokens to tokens. Estimate the request size in tokens from its bytes — `tokens = bytes //
BYTES_PER_TOKEN` with a conservative `BYTES_PER_TOKEN` (~4) — use that estimate for the `context_tokens`
comparison, and pass the same token estimate as `begin_request(max_input=...)` so the reserve and the window
agree (and `input_tokens > max_input` can actually trip). Update the byte-derived over-threshold cases in
`tests/sofa/test_gateway_context.py` to token values.

Acceptance:
- A step whose prompt is ~84 KB runs its research rounds under a declared 131072-token window without
  `context threshold reached`.
- For every settled request, `input_tokens <= max_input` holds (the reserve covers the actual input).
- The compaction/over-threshold guard cases still pass (a request that would exceed the window is still
  compacted or refused before it is sent).
