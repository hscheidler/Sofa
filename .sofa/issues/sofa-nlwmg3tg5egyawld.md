---
schema: 1
id: sofa-nlwmg3tg5egyawld
title: 要么从 CONTRACTS['define-done'] 中删除修订语句，以便差异保持在引用门控及其不变量之内，要么在 criteria()…
type: chore
created: '2026-12-16T00:33:31Z'
author: sofa
source: null
external_ref: sofa:review-finding:2ebd7a494f0e3439d6e1a3bf115d51b65b3ec19530ee164505ca3eb51ba5d64c
links:
- type: discovered-from
  target: sofa-149376b75bc2f7eb9c27fd8a39b1671c
- type: duplicates
  target: sofa-kborwh6yndy4pg5k
attachments: []
---

Independently found by the review of sofa-149376b75bc2f7eb9c27fd8a39b1671c (pull request #253) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: src/sofa/planning.py CONTRACTS['define-done'] 此差异添加的文本（'A criterion may carry an optional revision (a 40-hex sha) ... the pin is recorded with the criterion but not yet enforced by run_criteria'），针对未更改的 criteria() 验证器 planning.py:359-367；合并了存储的重复修订语句条目 bbdc74a1, c736c839, 9d034ee7, 827e75ae, ebb15467, 91cad427, 6a8739fc, 7253cfbb 的载体
scenario: define-done 输出遵循更新后的契约并在标准上包含 revision（一个 40 位十六进制 sha）；criteria()——根据其自身的不变量，此次变更未更改——要么拒绝未知键，拒绝遵循记录契约的输出，要么静默丢弃它，因此承诺的 pin 从未被记录。
expected: 此变更添加的调用者可见契约语句必须由其描述的实现和执行的用例支持：要么 criteria() 可证明容忍并记录标准上的 revision 键（由断言该字段存活的 checked_output 用例固定），要么此变更中不添加该语句。
observed: STILL OPEN at head 0eb7b68e - 修订语句存在于此轮 CONTRACTS 差异块中，没有任何执行证据：差异中没有 criteria() 差异块，变更自身的不变量仍然声明 'plan()/criteria() shapes unchanged'，没有收集到的用例构造带有 revision 键的标准或断言 pin 被记录，implementer_responses 为空。在存储的特征签名下以打开状态重新陈述。
evidence: 头指针差异块列表：CONTRACTS['define-done'] 差异块添加了修订语句；差异中不存在 criteria() 差异块；差异或收集到的清单中的测试都没有构造带有 revision 键的标准；绿色的 1129/1129 套件因此不包含该语句的执行证据。
suggested fix: 要么从 CONTRACTS['define-done'] 中删除修订语句，以便差异保持在引用门控及其不变量之内，要么在 criteria() 中实现修订透传，并使用已执行的用例固定带有 revision 的标准被 checked_output 接受并随 pin 记录；不要合并一个没有任何东西运行的已记录表面。
