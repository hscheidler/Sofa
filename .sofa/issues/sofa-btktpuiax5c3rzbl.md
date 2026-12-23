---
schema: 1
id: sofa-btktpuiax5c3rzbl
title: git blob bodies are decoded as strict UTF-8 while building review packets
type: chore
created: '2026-12-21T06:40:16Z'
author: sofa
source: null
external_ref: sofa:quality-review:8e99bd2785928feff7074237ab5ce41f
links:
- type: duplicates
  target: sofa-phvjmx43d6wvt5j3
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component delivery · class level
Location: src/sofa/delivery.py:source_bodies
Observed: Any non-UTF-8 source body in the touched set causes an uncaught UnicodeDecodeError during packet assembly; the tests only cover ASCII and therefore cannot detect it.
Expected: Blob bytes are decoded with an explicit policy (UTF-8 with replacement, or a declared project encoding), and binary/undecodable files are represented as unavailable or escaped rather than crashing the delivery step.
Evidence: The recorded smell evidence for src/sofa/delivery.py:source_bodies / commit_edits / Delivery._advance / head_lines lists subprocess.check_output(["git", "-C", tree, "cat-file", "blob", <blob>]).decode() repeated four times, with two variants omitting decode. tests/sofa/test_delivery_sources.py only exercises ASCII bodies (BASE_BODY = "VALUE = 1\n"). promote.py:refusal_body decodes HTTPError bytes with errors="replace", showing the intended tolerant pattern.
Suggested change: Introduce one blob-reading helper in delivery that returns text with a defined encoding policy, use it in source_bodies, commit_edits, _advance context and head_lines, and add a non-UTF-8 source test.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add a test in tests/sofa/test_delivery_sources.py that commits a latin-1 or binary file under src/sofa and calls source_bodies; assert a controlled replacement/refusal instead of UnicodeDecodeError, and run python -m unittest tests.sofa.test_delivery_sources.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_sources.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

source_bodies and the review-packet context repeatedly decode git cat-file blob output with .decode() and no error policy. A tracked source file containing non-UTF-8 bytes makes delivery._advance raise UnicodeDecodeError while assembling the packet, aborting a claimed delivery step. The promote refusal_body helper already uses decode("utf-8", "replace"), so the correct pattern exists elsewhere in the delivery/promote surface.
Finding key: blob-decode-strict-utf8
