---
schema: 1
id: sofa-4ueqju2hsvasmzso
title: Path-containment predicate is re-expressed four times with different checks,
  so one sink admits paths another rejects
type: chore
created: '2026-12-21T06:59:20Z'
author: sofa
source: null
external_ref: sofa:quality-review:9c2f93c468a1c1aada79c85ae1bc1302
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component delivery · function level
Location: src/sofa/implement.py:mutation_occurs / citation_paths / _validate_noop_block / safe_path
Observed: mutation_occurs omits the `.git` exclusion that safe_path and citation_paths apply; _validate_noop_block has a fourth, differently shaped variant. No shared primitive decides 'is this a repo-relative path we may act on', so validation strength depends on which function the reply reached.
Expected: One path predicate used by every sink (edits, citations, locations, no-op acknowledgements, blob reads) that rejects absolute paths, `..` components, `.git` components, NUL/odd whitespace and unicode-normalization variants, and is applied before a path can enter any stored or prompted text.
Evidence: Smell observation: "The path-safety predicate (no absolute path, no '..' component, no '.git' component) is re-expressed three times: in `safe_path`, in the `citation_paths` filter (`\"..\" not in parts and \".git\" not in parts and not PurePosixPath(path).is_absolute()`), and again in `mutation_occurs` (`PurePosixPath(value).is_absolute() or \"..\" in parts`), plus a fourth variant inside `_validate_noop_block`."
Suggested change: Add safe_path-style containment as the only path primitive and route citation_paths, mutation_occurs, _validate_noop_block, files_at/source_bodies callers and commit_edits through it; have it raise Refused naming the offending path so a bad reply is diagnosable.
Impact: medium · Effort: s · Confidence: high
Check/sensor: A table-driven test over the four sinks with the same hostile path list ('/etc/passwd', '../x', 'a/.git/hooks/pre-commit', 'src/ok.py') asserting all sinks return the same verdict; plus `grep -rn "is_absolute()" src/sofa/implement.py` showing a single occurrence inside the shared predicate.
Affected paths: src/sofa/implement.py, src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Untrusted model paths flow into several sinks: git blob reads for review packets, reported citation/location paths, no-op acknowledgements, and the edit commit. Each sink re-implements its own containment rule and the variants differ: some check for absolute paths and `..` only, one also rejects `.git`, none canonicalizes or resolves the path. A path that is refused at the edit sink can therefore be accepted at a reporting sink and reappear in prompts, review packets and evidence, and the weakest copy decides what the factory treats as repo-relative.
Finding key: path-predicate-divergence
