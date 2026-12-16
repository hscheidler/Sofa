---
schema: 1
id: sofa-im7ymlhzfrqb2pzs
title: 'File as its own documentation/sensor item, never part of this PR: state in…'
type: chore
created: '2026-12-15T07:49:44Z'
author: sofa
source: null
external_ref: sofa:review-finding:60018ba97975b1bdd5e90eade371e7cf171972e8f5f54965638c96cc45ca22a2
links:
- type: discovered-from
  target: sofa-69edae4f1f48cee4848c64552c77f110
- type: blocks
  target: sofa-nt2kbya5vq4puwry
- type: duplicates
  target: sofa-2xsdg4orugader5w
attachments: []
---

Independently found by the review of sofa-69edae4f1f48cee4848c64552c77f110 (pull request #165) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_dashboard.py:38-43 (_OUTBOUND pattern) and :190-194 (comment), against the C-no-egress wording and docs/design/dashboard-design.md sensor contract
scenario: A future contributor adds an outbound request to src/sofa/dashboard.py in a form outside the pinned needle list: a bare from-import (`from httpx import AsyncClient`, `from requests import get`), a raw `socket.socket()` followed by `.connect((host, port))`, or a subprocess CLI client (curl/wget).
expected: The C-no-egress guarantee as worded in the module comment - dashboard.py never makes an outbound request and the sensor fails on 'a raw socket connect' - should be backed by a tripwire that fires on every outbound idiom the comment names.
observed: The tripwire is mutation-proven on the nine canonical dotted needles (urllib.request, urlopen, urlretrieve, requests., http.client, httpx., aiohttp, socket.create_connection), but the bare from-import forms of requests/httpx, a variable-receiver socket connect, and subprocess clients produce no _OUTBOUND match; the comment's 'a raw socket connect' is only backed for socket.create_connection, the stdlib's outbound helper.
evidence: Static reasoning over the supplied alternation at :38-43 and the strength case at :534+: no alternative matches text with no dot after the client module name or a variable receiver, and no subprocess alternative exists. The old blanket _NETWORK pattern had the same textual nature and was always-red on the legitimate loopback listener, i.e. detecting nothing, and was removed by #101 before base b0ad433f - no truthful outbound sensor existed at base, so this change strictly adds detection rather than causing or newly exposing the recall gap.
suggested fix: File as its own documentation/sensor item, never part of this PR: state in docs/design/dashboard-design.md that the outbound sensor is a textual tripwire for canonical dotted client usage, and either add needles that catch bare from-imports and socket.socket()+connect without false-positiving on the loopback listener (widen _OUTBOUND and the strength case together), or record those idioms explicitly as out of scope.
