---
schema: 1
id: sofa-1f0cb02374bd3709313fafdeff8f3e5e
title: Finding status and severity have two owners (delivery and promote) with a deferred
  import between them, so consumers must know which module answers the question
type: task
created: '2026-12-23T04:26:03Z'
author: sofa
source: null
external_ref: sofa:task:sofa-1f0cb02374bd3709313fafdeff8f3e5e
links:
- type: parent-child
  target: sofa-xb2in3rchjnu6t42
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component delivery · component level
Location: src/sofa/delivery.py:review_result
Observed: Two vocabularies for one concept (delivery sev_rank vs promote severity_rank, delivery's open/pool aggregation vs promote.finding_status) and a function-local import that exists solely to survive the cycle.
Expected: One module owns finding severity/status (the vocabulary already lives in model_values as SEVERITIES/FINDING_STATUSES), delivery and promote both import it, and a consumer calls one function to know whether a finding is open and how severe it is — with no deferred import.
Evidence: delivery.py defines SEVERITY_SEVERITY_RANK/sev_rank/worsened and pools findings inside review_result, and review_result defers `from .promote import finding_status`. promote.py imports review_result from .delivery at module scope and separately defines SEVERITY, severity_rank(finding), FINDING_STATUS and the finding-status inference. src/sofa/decisions.py:decide documents the other half of the cycle: it records pr_reconcile = 'pending' rather than importing promote because that would 'cycle back through promote's own module-level import of this module'.
Suggested change: Move SEVERITY ordering, severity ranking and finding-open classification next to SEVERITIES/FINDING_STATUSES in model_values (or a finding module), import them from both delivery and promote, and delete delivery's local promote import and promote's duplicate severity_rank so decisions' pr_reconcile workaround can also be revisited.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: grep -n 'from .promote import' src/sofa/delivery.py (currently a function-local import in review_result) and a test asserting the identity used by both paths: from sofa.promote import finding_status; assert review-time open classification is that function; plus grep for duplicate definitions: grep -n 'def severity_rank\|def sev_rank\|^SEVERITY =' src/sofa/delivery.py src/sofa/promote.py.
Affected paths: src/sofa/delivery.py, src/sofa/promote.py, src/sofa/decisions.py, src/sofa/model_values.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

A consumer asking 'does this review round force rework, and how severe is each finding' today needs delivery.review_result plus delivery.sev_rank/worsened, and also promote.finding_status/severity_rank, because delivery's review_result reaches into promote via a function-local import while promote imports review_result at module scope. The same concept is defined twice with different names, so callers (and the review flow in promote) must know which ranking/status function applies where, and the split is only held together by the local import that dodges an import cycle.
Finding key: finding-status-dual-owner

Pinned intake evidence: {"expected":"One module owns finding severity/status (the vocabulary already lives in model_values as SEVERITIES/FINDING_STATUSES), delivery and promote both import it, and a consumer calls one function to know whether a finding is open and how severe it is \u2014 with no deferred import.","location":"src/sofa/delivery.py:review_result","observed":"Two vocabularies for one concept (delivery sev_rank vs promote severity_rank, delivery's open/pool aggregation vs promote.finding_status) and a function-local import that exists solely to survive the cycle.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"A consumer asking 'does this review round force rework, and how severe is each finding' today needs delivery.review_result plus delivery.sev_rank/worsened, and also promote.finding_status/severity_rank, because delivery's review_result reaches into promote via a function-local import while promote imports review_result at module scope. The same concept is defined twice with different names, so callers (and the review flow in promote) must know which ranking/status function applies where, and the split is only held together by the local import that dodges an import cycle.","sensor":"grep -n 'from .promote import' src/sofa/delivery.py (currently a function-local import in review_result) and a test asserting the identity used by both paths: from sofa.promote import finding_status; assert review-time open classification is that function; plus grep for duplicate definitions: grep -n 'def severity_rank\\|def sev_rank\\|^SEVERITY =' src/sofa/delivery.py src/sofa/promote.py."}
