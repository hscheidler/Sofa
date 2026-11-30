# Sofa — Software Factory

A software factory for lights-out agentic programming: it fixes defects and builds
features through spec-driven development. Input comes from other systems (issue
trackers, requirement databases); once a change is merged into the production
code base, other systems (CI, deployment, operations) take over.

The specification drives everything in this repository. See
[Requirements.md](Requirements.md), including Appendix A (candidate open source
components) and Appendix B (minimum implementation to experiment).

## Repository layout

| Path | Content |
| --- | --- |
| [Requirements.md](Requirements.md) | The specification: goals, tenets, processes, coordinator, security |
| [Code Review.md](Code%20Review.md) | Guidelines for bounded, comprehensive reviews of existing systems |
| [Code Smells.md](Code%20Smells.md) | Code smell catalog with strong/weak symptom labels |
| [ReadingList.md](ReadingList.md) | Field research: practitioners, research papers, and what they mean for the requirements |
| [Work Item Schema.md](Work%20Item%20Schema.md) | Metadata schema: Beads' pre-defined fields, the Sofa extension block, data kept outside the tracker |
| [Process Definition.md](Process%20Definition.md) | The concrete process: queue registry, step registry, step graphs for §1a–§1j and §2a–§2d, gates, budgets, runner responsibilities, gaps |
| [Beads Formula Assessment.md](Beads%20Formula%20Assessment.md) | Whether a Beads formula can carry the workflow: what it expresses, what the runner must supply, Beads' traps |
| [Project Configuration/](Project%20Configuration/README.md) | Vocabularies (severity, risk, cost bands, priority) where every level defines observable criteria and its effect |
| [Review Skill Drafts/](Review%20Skill%20Drafts/README.md) | Draft review skills: focused review perspectives (uninstalled drafts) |
| [Smell Mapping Skill Drafts/](Smell%20Mapping%20Skill%20Drafts/README.md) | Draft skills for mapping code smells (uninstalled drafts) |
| [Process Skill Drafts/](Process%20Skill%20Drafts/README.md) | Draft skills for the process steps: classify, route, define done, plan, protect sensors, implement, verify |
| [Common Activity Blurbs/](Common%20Activity%20Blurbs/README.md) | Shared instruction fragments appended to every inferential step |
| [3rd party/](3rd%20party/) | Third-party notes and examples, e.g. [pr-security-review.md](3rd%20party/pr-security-review.md): gathered ideas and reference material, **not an active input** — no process step or skill reads them |

## Status

Design phase. [Appendix B](Requirements.md#appendix-b-minimum-implementation-to-experiment)
defines two milestones: first classify and work Chufu's trusted TODO backlog with one shared
budget and manual Beads approvals; then add the agent message board and human inbox while
Chufu continues running. A local application build and full unit-suite pass count as a
successful merge in this experiment, not as evidence of sustained quality.
