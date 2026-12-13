---
schema: 1
id: sofa-zik53d74o7aq6yy4
title: Add an alarm subsystem (severity, channels, silence, auto-opened issue)
type: chore
created: '2026-12-12T12:01:35Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

Requirements 374 defines alarms: an alarm has a severity, is sent to configurable channels (Workbench, chat, e-mail) and can be silenced, and an alarm automatically opens an issue. Requirements 187/489/490 give the triggers: alarm on runnable work that makes no progress, on a stalled or missed deadline, and when budget is zero. None of this exists: today the controller simply goes idle (queue.idle no eligible issue) and nothing is recorded or delivered. This was visible overnight when every ready-for-implementation task was blocked behind one task parked for a missing forge credential, and the factory sat idle with no signal. Add an alarm subsystem: a severity-ordered alarm record on the store, a notifier to configurable channels, silencing, and the trigger points wired into the controller (stall with runnable work, budget zero, provider credit exhausted, missed deadline). An alarm must auto-open an issue so it re-enters internal intake.
