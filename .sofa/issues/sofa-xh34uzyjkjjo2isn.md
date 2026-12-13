---
schema: 1
id: sofa-xh34uzyjkjjo2isn
title: Implement the operator Inbox for open gates and approvals (requirements 4a)
type: chore
created: '2026-12-12T18:17:16Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

Requirements 4a, "Inbox", is not implemented, and its absence is felt directly right now: the project has 15 open human-gate questions and approvals with no place to see or answer them as a set. Each operator should have one inbox with all open questions and approvals across projects, ordered by priority and by how much work each one blocks; each request should show the situation, the choices and their consequences, links to the work item, and be answerable with one action; requests should have an owner, a deadline, reminders and escalation to another operator; every answer should be recorded on the work item together with who gave it and when. The Workbench should be reachable through more than one channel (web, chat) with channels added by adapters, and operator input is either a multiple-choice selection or a free-form conversation.

Implement the Inbox over the existing decision records: aggregate open gates across projects, order them by priority and by the work each blocks, expose the situation, the choices with their consequences and the work-item link, accept a one-action answer that records the operator and the time on the work item, and support owner, deadline, reminder and escalation. The web/chat adapter is where additional channels plug in.
