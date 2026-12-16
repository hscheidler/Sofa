---
schema: 1
id: sofa-6l2hmw5eg7nrp7vo
title: 针对 _task_texts 的头指针形式重新生成 C4 防护记录（变异从实际多行行中删除 `*(t.get('touchpoints') or [])`…
type: chore
created: '2026-12-16T00:33:51Z'
author: sofa
source: null
external_ref: sofa:review-finding:81d87b493ed7acca249865c80d41f37dcf6f56b3c5de13a8c7cb2f65bb1888b2
links:
- type: discovered-from
  target: sofa-149376b75bc2f7eb9c27fd8a39b1671c
- type: blocks
  target: sofa-fwy2esgh3rjlx2l3
attachments: []
---

Independently found by the review of sofa-149376b75bc2f7eb9c27fd8a39b1671c (pull request #253) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: src/sofa/planning.py _task_texts 在头指针差异中（多行防御形式 'plan() validated the task shape; the defensive read keeps a task that omits an optional field from failing the gate here instead of being scanned'），针对防护记录 C4-touchpoint，其变异旧字符串为 '    return [part for t in tasks for part in (t["title"], t["description"], *t["touchpoints"])]'；合并了存储的重复项 5ac034a2, 8d80898b, f2204478 的载体
scenario: 防护运行器在此头指针处重新执行 C4 变异证明：记录的旧字符串在头指针的 _task_texts 中缺失（现在是多行 t.get('title') 或 '' 形式），因此无法应用接触点删除变异，且记录的 'pass' 证明无法重现；接触点扫描的 C4 传感器在此头指针处未经验证。
expected: 记录的变异证明必须对应其保护的头指针：要么头指针保留变异针对的源形式，要么防护记录针对新形式重新生成（从实际头指针行中删除接触点元素）并执行新的证明，以便 C4 传感器可证明地针对现有代码触发。
observed: STILL OPEN at head 0eb7b68e - 与上一轮相比未变：头指针的 _task_texts 仍然是防御性多行 t.get('title') 或 '' 形式，而防护 C4 的记录旧字符串仍然是单行直接索引形式（其自身证据称其为 'Unique _task_texts line in head'），因此记录的通过证明无法对应此头指针，且 C4 传感器未针对现有代码得到证明。在存储的特征签名下以打开状态重新陈述。
evidence: 头指针差异的 _task_texts 主体与防护记录 C4 的变异旧/新字符串及其证据句的直接比较；guard_proofs C4 记录证明通过，细节为 'the guard case failed under the mutation'，由于变异的旧文本未在该处出现，无法针对头指针源重现该证明；绿色的 1129/1129 套件仅显示 C4 用例未变异通过，这无法证明传感器。
suggested fix: 针对 _task_texts 的头指针形式重新生成 C4 防护记录（变异从实际多行行中删除 `*(t.get('touchpoints') or [])` 元素）并重新执行其证明，以便 guard_proofs 反映此头指针；如果不打算进行防御性重写，请将 _task_texts 还原为现有防护针对的形式，并不变地重新运行证明。
