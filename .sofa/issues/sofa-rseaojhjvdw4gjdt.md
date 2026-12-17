---
schema: 1
id: sofa-rseaojhjvdw4gjdt
title: Missing content in dashboard-design.md
type: chore
created: '2026-12-17T01:01:05Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Design gaps
- Assumptions, explicit or implicit from requirements
  - No Authentication, this first implementation just hides itself on the local machine 127.0.0.1
  - Single client only. We don't deal with parallel requests
  - The dashboard is independent of the Sofa process, can shutdown or launch it and can display most information even if Sofa is in shutdown.
  - No state on server
- Scale
  - The system handles hundreds of issues and tasks. That means paginated lists are the main interaction mechanism. It will fail or become very inefficient when we have thousands or millions of tasks.
- Technologies used
  - Web Server
  - Graphics frontend
- User Interface
  - Verify that we are able to produce this data
  - Verify that we can produce the data fast enough to produce a single HTML stream, or if we need asynchronous load after the page has displayed.
  - If the user made changes, what happens on browser back?
  - Sidebar with an agent. It can see what the user is looking at. Typical questions will be "explain to me ...", instructions to file or make changes to issues or workflows.
  - We need multiple screens (tabs), content is incomplete, see requirements for more:
    - Current System Status - Running?, button to launch/shutdown; Alarms; Input Queue Size, In Progress work, Done; Current Agent count; Budget status (list of various budgets, current vs limit); Burndown chart per issue type
    - Inputs - Graph showing the size of each input queue over time. Graph showing the time from submission to ready-for-implementation per queue over time. List of new input issues, filter by queue, type, step. List allows selection of one item, activating an edit button. Edit can change title, body, next-step. ...
    - In Progress - Graph of count of in-progress issues over time. Group by priority, step. ...
    - Completed Work - ...
    - Inbox - List of tasks that require human input ...
    - Experiments - ...
    - Settings
      - See, Inspect, Add, Remove Providers. Inspect or Change provider level budgets.
      - See, Inspect, Add, Remove Models from Providers. Assign, Unassign to/from pools. Inspect or Change model level budgets.
      - See workflow queues, steps, gates. Preferably as a graph.
  - Service
    - How is the server started and stopped? Manually? Automatically by the OS?
    - Sofa is platform independent. Can this service be independent too?
- Development Plan
  - Milestones
    - 1 - General structure of tabs and sidebar. Each tab loads a static HTML with a mockup of its content
    - 2 - Inbox content readonly
    - 3 - Inbox interactions
    - 4 - ...

Update the design document to address the design gaps.
