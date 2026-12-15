---
schema: 1
id: sofa-uzki6545icvlhump
title: Wrap json.loads in try/except json.JSONDecodeError and raise Refused('invalid…
type: chore
created: '2026-12-14T11:02:21Z'
author: sofa
source: null
external_ref: sofa:review-finding:3ac75357e4b65da2ceed9862fb0ed044d180c980c2120fe69a69c43765caecb0
links:
- type: discovered-from
  target: sofa-c26bef31259b7385b3996cc85b68ed20
attachments: []
---

Independently found by the review of sofa-c26bef31259b7385b3996cc85b68ed20 (pull request #137) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: src/sofa/research.py search() — args = json.loads(function['arguments']) — a pre-existing line appearing as unchanged context in this diff.
scenario: A tool call whose arguments payload is not valid JSON reaches search().
expected: Per the tool's error contract, malformed arguments are refused with Refused('invalid search_issues arguments') like every other invalid input.
observed: json.loads runs before any validation, so a JSONDecodeError propagates instead of the pinned Refused error — the same contract-escape shape finding 31f77dff records for closed_recent's timestamp conversion, but in pre-existing lines this change did not touch.
evidence: Base and head both read; the line is unchanged context in the supplied diff. ArgumentGuards pins refusals only for well-formed-JSON payloads; no case pins a non-JSON arguments string. New signature this round; classified pre-existing-unrelated, so it is separate work and not divergence of this change.
suggested fix: Wrap json.loads in try/except json.JSONDecodeError and raise Refused('invalid search_issues arguments'); pin with one ArgumentGuards refusal case for a non-JSON arguments string.
