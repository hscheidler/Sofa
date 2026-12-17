---
schema: 1
id: sofa-qjdpdqyepkaw52f3
title: Specification based workflow
type: chore
created: '2026-12-15T05:41:38Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-qljhpcsey6wamuvc
attachments: []
---

Create a second default workflow that models a specification driven development process. 
Research the needs for a spec driven process.
Main difference to the existing workflow:
- Enhancements get a step to write a design document based on feature-design skill. The document is reviewed by human. There might be multiple iterations of design improvements and human review.
- Once the design is approved, generate the development plan, task breakdown and produce ready-for-implementation tasks.
- Defects and refactoring issues are grouped thematically for a component or functional area. An incremental design is produced. Same review process as enhancement designs.
- PRs always get a human review once it passes the automated reviews. Only after it gets a human approval, the next step merges the code.

Name this workflow the "Specification driven development". Name the currently existing workflow the "Lights-out Software Factory".
