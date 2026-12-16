---
schema: 1
id: sofa-fzac74t644vrozgr
title: 在 src/sofa/planning.py 中使门控在跳过时也失败关闭：将 resolve…
type: chore
created: '2026-12-16T00:34:10Z'
author: sofa
source: null
external_ref: sofa:review-finding:fc6b59a16f50b8a794a6dae46de21abae1aeb6dfd5c58aa40efe65daab752e54
links:
- type: discovered-from
  target: sofa-149376b75bc2f7eb9c27fd8a39b1671c
- type: blocks
  target: sofa-vwbel623fzxu5z4u
- type: duplicates
  target: sofa-eelkdloqtiwj2ygp
attachments: []
---

Independently found by the review of sofa-149376b75bc2f7eb9c27fd8a39b1671c (pull request #253) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: src/sofa/planning.py citation_gate/refuse_unresolved（门控接受路径），针对预先存在的 resolve 契约（由收集清单中的 tests.sofa.test_citation_resolution.ReadFailureCase.test_read_failure_degrades_to_skip 固定）
scenario: 一个受门控的 define-done 或 plan-tasks 输出引用了在基础版本存在但在快照中无法读取的路径（不可读文件、权限或瞬态 IO 失败）；resolve 将读取失败降级为跳过并回答 ''，因此 citation_gate 看不到拒绝，输出在从未验证该引用的情况下通过了门控。
expected: 门控不得接受它无法验证的引用：来自 resolve 的跳过答案不是引用已解析的证据，因此门控应该拒绝（或记录）跳过的引用，或者变更必须使用已执行的用例记录 skip-passes 为预期的行为。
observed: 在头指针 0eb7b68e 处为新：门控仅连接到 resolve 的拒绝字符串；resolve 的跳过路径（记录在变更自身的不变量 'resolve still never raises' 中，并在清单中由 ReadFailureCase 固定）产生 '' 并通过 citation_gate，并且 test_citation_gate.py、test_planning.py 或 test_define_done_surface.py 中的没有用例驱动通过门控的读取失败引用，因此接受未经核实的引用的跳过路径既未执行也未固定。此问题不在上一轮的发现集中，因此本轮验证在此特征签名上存在分歧。
evidence: collected test_inventory 条目 tests.sofa.test_citation_resolution.ReadFailureCase.test_read_failure_degrades_to_skip（resolve 的已记录跳过契约；citations.py 根据变更自身的不变量未受影响）；头指针差异显示 citation_gate 仅在来自 resolve 的真实拒绝字符串上引发 Refused；防护集 C0-C4 不包含读取失败变异；implementer_responses 为空。
suggested fix: 在 src/sofa/planning.py 中使门控在跳过时也失败关闭：将 resolve 的跳过答案与解析答案区分开来（例如，让门控调用每个引用路径的解析，并在无法读取引用时拒绝），在 tests/sofa/test_citation_gate.py 中添加一个用例，驱动通过门控步骤的读取失败引用并断言拒绝，并添加匹配的防护变异，以便该用例携带证明；或者，在门控注释中将 skip-passes 记录为预期的，并使用已执行的用例固定该记录的行为。
