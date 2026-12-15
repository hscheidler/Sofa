---
schema: 1
id: sofa-vldjngl3oeo7lrx5
title: 'Pin load_yaml''s parse-failure signal (guard: malformed YAML text through…'
type: chore
created: '2026-12-15T13:21:16Z'
author: sofa
source: null
external_ref: sofa:review-finding:4c026aa6753ba5ea33cfa4082f7587e1d34c1b326461c66dc431ca734d5f7701
links:
- type: discovered-from
  target: sofa-ad3cb255c1954347a75688c01c117e74
- type: duplicates
  target: sofa-zv5v5jjcaoxzdwhp
attachments: []
---

Independently found by the review of sofa-ad3cb255c1954347a75688c01c117e74 (pull request #208) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/project_config.py load_yaml/gateway_rows read path (gateway_rows at project_config.py:66-69; load_yaml definition not supplied in this review's inputs)
scenario: A malformed YAML catalog (text that PyYAML cannot parse) is saved to SHARED/config/gateway/strata.yaml. If load_yaml surfaces PyYAML's yaml.YAMLError directly rather than wrapping it as ValueError, gateway_rows() raises a type outside route_parallel_caps()'s caught tuple (OSError, ValueError, KeyError, TypeError) and the degradation to {} silently does not hold for the most common real-world catalog corruption.
expected: Either load_yaml's parse failures are raisable as one of the four caught types (then the existing tuple is correct and this item closes), or the catalog read path raises a stable documented error family that read-side consumers can contain uniformly.
observed: Not establishable from the supplied evidence: load_yaml's definition is not in the diff or the supplied head-source excerpts; the guard pins only ValueError; the codebase precedent gateway_binding() (project_config.py:267-271) catches bare Exception on its read path, which suggests read paths here tolerate unstable failure types rather than pinning them.
evidence: The catch tuple and the ValueError-only guard are confirmed in the diff; the load_yaml failure type is not. The check that decides it: read load_yaml's definition or add a guard that gateway_rows surfaces a malformed-YAML body as one of the types route_parallel_caps catches; if it leaks YAMLError, either wrap it in load_yaml or catch Exception in route_parallel_caps as gateway_binding() does.
suggested fix: Pin load_yaml's parse-failure signal (guard: malformed YAML text through gateway_rows raises one of the documented types) and align route_parallel_caps' tuple with it; do not hold this pull request for it - the change neither weakens nor widens the pre-existing leak.
