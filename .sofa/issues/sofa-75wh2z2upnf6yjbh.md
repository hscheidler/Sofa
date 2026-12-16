---
schema: 1
id: sofa-75wh2z2upnf6yjbh
title: 在 tests/sofa/test_citation_gate.py 中添加两个用例：(1) checked_output({'step':…
type: chore
created: '2026-12-16T00:32:54Z'
author: sofa
source: null
external_ref: sofa:review-finding:a5f79624567301be7445c3732f8900ae1177416cb7568f2fc32ed6905d6377a5
links:
- type: discovered-from
  target: sofa-149376b75bc2f7eb9c27fd8a39b1671c
- type: blocks
  target: sofa-ozd4w7wcb4tkyala
attachments: []
---

Independently found by the review of sofa-149376b75bc2f7eb9c27fd8a39b1671c (pull request #253) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: src/sofa/planning.py bound_tree（pin/ctx 分支）及其在 checked_output 文档字符串中的生产激活声明；合并了存储的重复 bound_tree 条目 9197bc24, 3e15ff78, e7c45bd1, 02f1f7b9, d1bcae65, d590446f, ef3e2cfa, debf9487, 35bc4d1b, 35ce54fb 的载体
scenario: bound_tree 的 pin/ctx 分支中的一次回归（或原始缺陷）静默地解除了生产激活路径的武装：依赖 pin/ctx 绑定的生产环境调用者在每个门控步骤上都会收到失败关闭拒绝，并且套件中没有任何检查失败。
expected: 生产环境中激活门控的机制必须被执行并由测试套件固定：至少有一个用例驱动 checked_output 进行门控步骤，快照绑定在 pin 或 ctx 上且没有显式关键字（对照植入的树接受，对照缺失的树拒绝），因此破坏绑定的变异体（mutant）会失败。
observed: STILL OPEN at head 0eb7b68e - 所需的用例未添加：差异的测试文件仍然包含零个在 pin 或 ctx 上绑定快照的调用（每个武装测试装置都将 tree=str(root) 作为关键字传递；每个失败关闭的测试装置在 pin 和 ctx 上都省略了它），并且防护集仍然确切地包含五个 C0-C4 变异，均未触及 bound_tree，因此删除循环或损坏 holder.get('tree') 的变异体在 1129/1129 套件中依然存活。这个未执行的 pin/ctx 表面也是该变更自身从未被任何检查运行过的新路径。在存储的特征签名下以打开状态重新陈述。
evidence: 将头指针差异测试文件中的每个 checked_output 调用与 bound_tree 主体进行读取比较；guards 记录确切列出了对 src/sofa/planning.py 的五个变异，均不在 bound_tree 中，并且每个 guard_proofs 条目都在 bound_tree 主体之外命名了一个用例；implementer_responses 为空。
suggested fix: 在 tests/sofa/test_citation_gate.py 中添加两个用例：(1) checked_output({'step': 'define-done', 'policy': {}, 'tree': str(root)}, item, output, {}) - pin 上的快照，无关键字 - 断言解析设计被接受；(2) 对照空树使用相同的 pin 绑定，断言记录的缺失路径拒绝；添加一个 bound_tree 循环删除变异到防护集，以便这些用例携带证明。
