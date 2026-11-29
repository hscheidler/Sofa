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
| [Review Skill Drafts/](Review%20Skill%20Drafts/README.md) | Draft review skills: focused review perspectives (uninstalled drafts) |
| [Smell Mapping Skill Drafts/](Smell%20Mapping%20Skill%20Drafts/README.md) | Draft skills for mapping code smells (uninstalled drafts) |
| [3rd party/](3rd%20party/) | Third-party notes, e.g. [pr-security-review.md](3rd%20party/pr-security-review.md) |

## Status

Design phase. The experimental implementation is sketched in Appendix B of the
requirements; it runs one installation against one git repository using Beads,
OpenCode, LiteLLM and self-hosted Langfuse.
