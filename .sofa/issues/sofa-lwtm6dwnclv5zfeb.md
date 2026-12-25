---
schema: 1
id: sofa-lwtm6dwnclv5zfeb
title: Model-influenced XML inventory is parsed with the general-purpose ElementTree
  parser
type: chore
created: '2026-12-21T06:59:37Z'
author: sofa
source: null
external_ref: sofa:quality-review:334a143963623dc74d1b8b33cd27d309
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component delivery · function level
Location: src/sofa/delivery.py:inventory
Observed: A parser that expands entities and accepts arbitrary depth/tree shape is used on an artifact whose content the untrusted implementer step controls; there is no byte cap, no expected-element/schema check, and the extracted names are trusted downstream when matching guards to criteria.
Expected: The inventory is read through a non-expanding parser or a strict, allowlisted reader (defusedxml, or expat with entity expansion disabled) with a document-size limit; unexpected elements, oversized documents, or paths failing the path predicate are refused by name instead of being turned into guard matches.
Evidence: Module header: `import xml.etree.ElementTree as ET`. Smell observation: "inventory() reads unit-inventory.xml from a run_checks report directory". The conformance fixture shows the model-authored side producing that document: test/unit.cpp prints "<MatchingTests><TestCase><Name>nonnegative value</Name><SourceInfo><File>" __FILE__ ... i.e. test names and paths written by the compiled test the implementer supplied.
Suggested change: Parse the inventory with defusedxml.ElementTree (or expat with external-entity and entity-expansion handling disabled) behind a size cap, iterate only the expected element path, and run every extracted path through the shared containment predicate before using it as a guard case or stored evidence.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: A unit test in tests/sofa/test_delivery_records.py style that feeds inventory() an inventory containing a DOCTYPE entity reference and a multi-megabyte nested document, asserting a clean Refused (never memory growth or a stack overflow), plus a test that a <TestCase> whose <File> is '../x' or '/etc/passwd' is not used as a guard match.
Affected paths: src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The unit-test inventory used to match guard case names is XML produced by the project's compiled test binary listing its own test names and source paths. The implementer model writes the test sources, so the text inside that document is model-influenced. It is read back by Delivery's inventory helper through xml.etree.ElementTree with no size bound and no element allowlist, then its case names and file/line values are used for guard matching and recorded as evidence. A document with entity expansion or an unexpected shape reaches a parser chosen for convenience rather than for hostile input.
Finding key: inventory-xml-unhardened
