---
schema: 1
id: sofa-opzbazxh3uwrhlks
title: Refactoring scheduler
type: chore
created: '2026-12-15T05:28:47Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-ypp5cvd3lgjupcp5
attachments: []
---

Once Sofa has scheduling ability, schedule a monthly workflow for:
Generate heatmaps for code quality for different quality criteria:
- Defect density. Scan the defect fixes of the last month and identify files and component with higher number of changes for the fixes. This can be file or even function level precision. Scan the open defects and identify components with the most open defects weighted by priority.
- Change density. Similar as defect density, but based on enhancements.
- Code Smells. Using the smell skills identify components, files and functions with strong smells.

For each day until the next heatmap scan, schedule a scan with the following skills, in order of priority (code area with highest defect density, change density or code smells) descending
- review-api-consumer-fit
- review-api-contract
- review-architecture
- review-behavior
- review-component-design
- review-data-durability
- review-documentation
- review-error-handling
- review-journey-correctness
- review-journey-recovery
- review-performance
- review-privacy
- review-production-operations
- review-protocol-contract
- review-protocol-resilience
- review-readability
- review-security-access-control
- review-security-attack-surface
- review-security-input-handling
- review-security-memory-concurrency
- review-state-resources
- review-test-evidence

Once a month, schedule a scan with
- review-build-reproducibility
- review-build-supply-chain
- review-release-recovery

Each scan identifies opportunities for code quality improvements and creates new sofa issues if the improvement is very low effort or has strong impact on the code quality aspect it was scanning for.

Spread the scans over the day.
