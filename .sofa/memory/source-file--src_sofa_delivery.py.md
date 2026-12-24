---
schema: 1
key: source-file--src_sofa_delivery.py
created: '2026-12-23T07:59:21Z'
expires: null
status: active
source:
- sofa-87333d036ad8d9f3659016573f4d7803
links: []
supersedes: []
---

{"created": "2026-12-23T07:59:21Z", "evidence": "src/sofa/delivery.py diff: branches `elif step == \"related-tasks\":`, `elif step == \"protect-tests\":`, `elif step == \"implement\":`, `elif step == \"check-build\":`, `elif step == \"verify-done\":`, `elif step == \"verify-quality\":`, `elif step == \"review-prepare\":`, `elif step == \"adversarial-review\":`, `elif step == \"merge\":` are unchanged, while each branch's `nxt` now reads DELIVERY_STEPS[step].successor. The accessor test patches DELIVERY_STEPS and never calls _advance.", "expected": "The single step table described in the change (DELIVERY_STEPS) is the only place step names live, and _advance dispatches on it.", "id": "delivery-step-dispatch-still-literal-in-_advance", "location": "src/sofa/delivery.py:Delivery._advance", "observed": "_advance still hardcodes every step name in its if/elif chain; only the successor assignments (`nxt = DELIVERY_STEPS[step].successor`) read the table. Renaming a key in the table works for the accessor test (which only reads state_of) but not for dispatch.", "path": "src/sofa/delivery.py", "revision": "940b93eb29517f2d38ff005cef111939d37e2202", "scenario": "A developer renames or reorders a step in DELIVERY_STEPS expecting the workflow to follow the table. The `if step == \"related-tasks\"` / `elif step == \"protect-tests\"` / ... chain in _advance still matches literal strings, so the renamed step falls through to `raise ValueError(\"unknown delivery step: \" + step)` even though the table and the new accessor report the renamed name.", "severity": "minor", "source": "sofa-87333d036ad8d9f3659016573f4d7803"}
