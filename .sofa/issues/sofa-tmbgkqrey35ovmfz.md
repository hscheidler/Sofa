---
schema: 1
id: sofa-tmbgkqrey35ovmfz
title: 通过此变更连接树：将 runner 持有的基础修订快照传递给 define-done 和 plan-tasks 的生产环境调用点处的…
type: chore
created: '2026-12-16T00:32:35Z'
author: sofa
source: null
external_ref: sofa:review-finding:339c4bab4a9e36f336f20c65b352fbb3abb0ec890479abea2272452178c01a00
links:
- type: discovered-from
  target: sofa-149376b75bc2f7eb9c27fd8a39b1671c
- type: duplicates
  target: sofa-mmei4pwrxkir22ea
attachments: []
---

Independently found by the review of sofa-149376b75bc2f7eb9c27fd8a39b1671c (pull request #253) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: src/sofa/planning.py checked_output 中的失败关闭分支（`if step in GATED_STEPS and not tree: raise Refused(CITATION_TREE_REQUIRED)`）位于 bound_tree(pin, ctx, tree) 之后，且 checked_output 的生产环境调用点在受影响的文件之外；合并了存储的重复接线条目 8b25d5bf, 1bead78d, 31c1dc30, 78fbde0f, fc0e3f3f, db5afe0f, 970645de, 81a11c67, 6f2b5302, 2971f675, a0c32155, e13d1342, 6e2080ad, 362843c3, 64d920ea, 8616aacc, bf8f03fe, c540d871, d8489b65, f7fe5fdb, fca141b3, fe5d5771 的载体——一个缺陷，而非多个
scenario: 进程 runner（未被此次差异更改）通过调用 checked_output(pin, item, output, ctx) 来执行 define-done 或 plan-tasks 输出的正常步骤验证，完全符合基本签名调用点的要求；除非该调用者已经设置了 pin['tree'] 或 ctx['tree']，否则 bound_tree 返回 None，且门控分支在进行任何验证之前引发 Refused('citation gate needs the base-revision snapshot')。
expected: 在生产步骤上激活门控必须使每个生产环境调用者都能满足它：要么此存储库中的调用者可证明提供了基础修订快照（关键字、pin['tree'] 或 ctx['tree']），要么失败关闭激活与该接线一起落地，并且一个检查执行生产激活路径。
observed: STILL OPEN at head 0eb7b68e - 所需的修复未再次应用。此轮差异未包含针对此发现的任何实质性内容：没有生产环境调用点差异块（hunk），implementer_responses 为空，没有证据表明任何生产环境调用者绑定或传递了快照，套件计数在 1129 处未变，因此没有新的用例执行激活路径；合并注释仍然记录着 main 的 skip-when-no-tree 分支被失败关闭拒绝所取代，保持了 armed-without-wiring 状态。在存储的特征签名下以打开状态重新陈述。
evidence: 头指针 0eb7b68e 差异块仅限于 src/sofa/planning.py 和三个测试文件；唯一的武装（armed）测试装置将 tree=str(root) 作为关键字传递，而套件中唯一的生产形态调用是失败关闭的测试装置，这证明了拒绝，而不是激活；防护集正是 C0-C4，均未触及 bound_tree 或生产调用者；implementer_responses 为空。
suggested fix: 通过此变更连接树：将 runner 持有的基础修订快照传递给 define-done 和 plan-tasks 的生产环境调用点处的 checked_output（关键字、pin['tree'] 或 ctx['tree']——调用者实际持有的任何一个），并在 runner 源代码或已执行的集成检查中演示这一点；如果接线被刻意推迟，请将失败关闭激活移至相同的接线变更中，以便没有合并状态拒绝每个门控步骤；保留一个执行生产激活路径的防护。
