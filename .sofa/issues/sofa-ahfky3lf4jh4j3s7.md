---
schema: 1
id: sofa-ahfky3lf4jh4j3s7
title: Replace parallel family/process/review-skill tables with single registries
type: chore
created: '2026-12-23T10:29:51Z'
author: sofa
source: null
external_ref: sofa:quality-review:b9376d14a1254897e3375fa0d7e21618
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component quality · component level
Location: src/sofa/quality.py:FAMILY_ORDER,FAMILY_SKILLS,FAMILY_WEIGHTS,QUALITY_PROCESS_ENTRY_STEPS,QUALITY_PROCESS_MODES,QUALITY_PROCESS_SCHEDULES,PROJECT_REVIEW_PERSPECTIVES,AREA_REVIEW_LEVELS
Observed: One fact (the family/process/review catalogue) is encoded in several parallel literals and must be kept in sync by hand.
Expected: A single registry/value object per concept provides order, skill, weight, schedule and review metadata; loops consume the registry, and the profile/config is the single owner of review-skill declarations (or is validated from one source).
Evidence: Three parallel mappings keyed by the same three process ids; FAMILY_ORDER/FAMILY_SKILLS/FAMILY_WEIGHTS keyed by the same six family names; loops in _scan_slices, _score_snapshot, _delta_section, render_report and _trend_section iterate FAMILY_ORDER; test `test_project_and_area_perspectives_partition_all_review_skills` asserts the union of quality constants equals profile['review_skills'].
Suggested change: Define one `SmellFamily` tuple/dataclass registry and one `QualityProcess` registry; derive FAMILY_ORDER/SKILLS/WEIGHTS and process tables from them; remove duplicated review-perspective literals or validate them against profile config in one place.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_quality_schedule tests.sofa.test_quality.ReviewHookupTests.test_project_and_area_perspectives_partition_all_review_skills; add a test that derives report columns from the registry and fails if a registry entry lacks required fields.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality_schedule.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Family identity is spread across FAMILY_ORDER, FAMILY_SKILLS, FAMILY_WEIGHTS and repeated literal tuples in _scan_slices and coverage bookkeeping; process identity is repeated across QUALITY_PROCESS_ENTRY_STEPS, QUALITY_PROCESS_MODES and QUALITY_PROCESS_SCHEDULES; review-skill catalogue is also duplicated between quality.PROJECT_REVIEW_PERSPECTIVES/AREA_REVIEW_PERSPECTIVES and the profile's review_skills, with a test existing only to keep them in lockstep. Adding one smell family or process requires coordinated edits in multiple tables and every loop that iterates FAMILY_ORDER (coverage seeding, normalization, delta, report header/rows, trend columns).
Finding key: parallel-quality-registries
