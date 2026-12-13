---
schema: 1
id: sofa-pg75axy7v37mht2v
title: Compact or hand over when a step context grows too full
type: chore
created: '2026-12-12T16:17:19Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

Requirement 455: "Agents misbehave when their context gets too full. The thresholds depend on the model and even on the model variation. The Coordinator can force compaction or a hand-over to a new agent." Nothing implements this today. A step grows its own context until the model degrades or the completion budget is exhausted, and the only recovery is the flat retry that reruns the step from scratch. This was visible overnight: research steps ran dozens of tool rounds on a large context and then returned a malformed or empty final answer, and the step was simply retried.

Add context management to the Coordinator: a per-model (and per-variant) context threshold in configuration; when a step's working context approaches it, either compact the conversation (summarize completed tool rounds into a durable hand-over blurb) or hand the work to a fresh agent that starts from the hand-over and the durable records. Record which runs were compacted or handed over so their waste accounting is correct, and keep the protected evidence (criteria, guards, executed checks) out of the compaction loss path.
