---
schema: 1
id: sofa-ctwxbr7zntzilozs
title: Split discover_components into pure discovery and explicit persist/reuse
type: chore
created: '2026-12-23T10:38:05Z'
author: sofa
source: null
external_ref: sofa:quality-review:46a9ed2d89aa6d95e141730377401f67
links:
- type: duplicates
  target: sofa-ygfqglkpshd2fla6
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component quality · component level
Location: src/sofa/quality.py:discover_components
Observed: A query-named call has a filesystem side effect and a cache-lookup branch; there is no way to discover without writing, to force refresh, or to inspect the persisted map read-only; the returned provenance mixes this call's behavior with the stored map's provenance.
Expected: Separate read-only load, pure discovery, and explicit persist (or a documented refresh flag), with returned provenance describing the actual discovery performed.
Evidence: test_structural_map_assigns_source_and_mirrored_tests asserts `self.assertTrue((repo / ".sofa" / "quality" / "components.json").is_file())` after `quality.discover_components(repo)`. test_model_grouping_is_validated_and_persisted asserts `self.assertEqual(len(calls), 1)` after a second discover_components call with the same model_call. `mapping["origin"]` is asserted as "model" vs "structural".
Suggested change: Expose load_component_map(repo) (no writes), discover_components(repo, ..., refresh=False) that returns a plan and writes only via persist_component_map, and make the origin field report the origin of the map that is actually returned.
Impact: medium · Effort: m · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_quality.ComponentDiscoveryTests -v, plus a test asserting discover_components(..., refresh=True) always calls the model and a load_component_map path that performs no writes.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

discover_components both discovers and persists components.json, and on a second call it silently returns the persisted map without invoking the model. The returned `origin` value (structural/model/memory) therefore describes where the persisted map came from rather than what this call did, so a caller cannot request a fresh discovery or a read-only inspection, and cannot tell whether any work was performed.
Finding key: discover-components-side-effect-leak
