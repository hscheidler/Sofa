---
schema: 1
id: sofa-4qlrvoyacfytirqh
title: Ledger books max_input as bytes but bounds and prices it as tokens
type: chore
created: '2026-12-14T10:54:04Z'
author: sofa
source: null
external_ref: null
links:
- type: duplicates
  target: sofa-wkliv32a26dkcr2z
attachments: []
---

# Ledger books max_input as bytes but bounds and prices it as tokens

## Observed

Every caller of `Ledger.begin_request` passes the request's prompt size in **bytes**
(`gateway._completion`: `bound` from `len(...encode())`; `implement.Worker.model_turn`:
`bound = sum(len(m["content"].encode()) + 64 ...)`), and gateway's own docstring says "the
ledger books max_input in bytes".

`begin_request` then treats `max_input` as **tokens**:

- `diwan/__init__.py:487` `worst = max_input * input_usd_per_token + ...` — the USD worst case is
  over-counted ~4x, so the step's `ceiling` is consumed ~4x too fast and a large-context step is
  refused `request exceeds step reservation or model cap` before sending.
- `diwan/__init__.py:489` `max_input + max_output + tokens > r["tokens"]` — a byte size is compared
  against a token reserve, so the effective input allowance is ~1/4 of the reserved tokens.
- `diwan/__init__.py:523` `settle`: `input_tokens > q["max_input"]` — the provider's real input
  tokens are compared against a byte count, so this bound check **never fires**. A request that
  overruns its reserved input is settled anyway.

Confirmed by `Worker.model_turn` refusing at `begin_request` for `sofa-876882f29bee5d112c0b57ccdcece77e`
(`Refused: request exceeds step reservation or model cap`, held for inspection): a reworked item whose
implement context grew past the (byte-sized) reservation.

## Expected

One unit for `max_input` everywhere. Its name and the `"invalid request token bounds"` guard say
**tokens**, and `settle` compares real tokens to it, so the callers should pass a token estimate and
`worst`/the reserve check are then correct.

## Why the obvious fix (`bound // BYTES_PER_TOKEN`) is not enough

`BYTES_PER_TOKEN = 4` is the *average* bytes-per-token for English; code and JSON tokenize denser
(~3). Passing `bound // 4` makes `settle`'s bound check active and then refuses roughly half of
legitimate requests whose real `input_tokens` exceed the estimate. A correct fix must make the
estimate **conservative** (never below the provider's real input tokens) or have the ledger own the
conversion, and it must update `test_gateway_context`'s fixtures (they read the byte `bound` back).
