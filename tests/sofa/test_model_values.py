"""Translated model enum values normalize onto canonical machine tokens without dropping data."""

import json
import unittest

from sofa import planning, runner
from sofa.implement import validate_model_output, verdict_of
from sofa.model_values import (ATTRIBUTIONS, DISPOSITIONS, EVIDENCE_STRENGTHS, FINDING_STATUSES,
                               IMPACT_LEVELS, INTEGRITIES, LIKELIHOOD_LEVELS, PROTECTION_VERDICTS,
                               REVIEW_VERDICTS, RISK_LEVELS, SEVERITIES, SOURCE_TRUSTS,
                               canonical_enum, canonicalize_step_output)
from sofa.promote import Promoter, finding_status


class ChineseEnumCanonicalizationTests(unittest.TestCase):
    def test_observed_review_vocabulary_maps_to_canonical_english(self):
        self.assertEqual(canonical_enum("拒绝", REVIEW_VERDICTS), "reject")
        self.assertEqual(canonical_enum("通过", REVIEW_VERDICTS), "LGTM")
        self.assertEqual(canonical_enum("阻塞", REVIEW_VERDICTS), "blocked")
        self.assertEqual(canonical_enum("中", RISK_LEVELS), "medium")
        self.assertEqual(canonical_enum("高风险", RISK_LEVELS), "high")
        self.assertEqual(canonical_enum("引入", ATTRIBUTIONS), "introduced")
        self.assertEqual(canonical_enum("新暴露", ATTRIBUTIONS), "newly-exposed")
        self.assertEqual(canonical_enum("预先存在无关", ATTRIBUTIONS), "pre-existing-unrelated")
        self.assertEqual(canonical_enum("严重", SEVERITIES), "critical")
        self.assertEqual(canonical_enum("主要", SEVERITIES), "major")
        self.assertEqual(canonical_enum("次要", SEVERITIES), "minor")
        self.assertEqual(canonical_enum("琐碎", SEVERITIES), "trivial")
        self.assertEqual(canonical_enum("打开", FINDING_STATUSES), "open")
        self.assertEqual(canonical_enum("已处理", FINDING_STATUSES), "addressed")
        self.assertEqual(canonical_enum("跟进", FINDING_STATUSES), "follow-up")
        self.assertEqual(canonical_enum("降级——性能下降", IMPACT_LEVELS), "degraded")
        self.assertEqual(canonical_enum("阻塞——无法继续", IMPACT_LEVELS), "blocked")
        self.assertEqual(canonical_enum("罕见", LIKELIHOOD_LEVELS), "rare")
        self.assertEqual(canonical_enum("总是", LIKELIHOOD_LEVELS), "always")
        self.assertEqual(canonical_enum("静态推理", EVIDENCE_STRENGTHS), "static-reasoning")
        self.assertEqual(canonical_enum("代码中已确认", SOURCE_TRUSTS), "confirmed-in-code")
        self.assertEqual(canonical_enum("已评估", DISPOSITIONS), "assessed")

    def test_step_enums_cover_delivery_and_planning_types(self):
        self.assertEqual(canonical_enum("受保护", PROTECTION_VERDICTS), "protected")
        self.assertEqual(canonical_enum("新增后受保护", PROTECTION_VERDICTS), "protected-after-additions")
        self.assertEqual(canonical_enum("未受保护", PROTECTION_VERDICTS), "unprotected-with-reasons")
        self.assertEqual(canonical_enum("传感器完好", INTEGRITIES), "sensors-intact")
        self.assertEqual(canonical_enum("可执行", ("executable", "checklist")), "executable")
        self.assertEqual(canonical_enum("重试", ("allow_exception", "retry", "park")), "retry")
        self.assertEqual(canonical_enum("无法解决", ("resolved", "rework", "unresolvable")), "unresolvable")
        self.assertEqual(canonical_enum("未复现", ("reproduced", "not-reproduced")), "not-reproduced")
        self.assertEqual(canonical_enum("重复", ("unique", "duplicate", "unresolved")), "duplicate")
        self.assertEqual(canonical_enum("高", RISK_LEVELS), "high")
        self.assertEqual(canonical_enum("不确定", ("yes", "no", "unsure")), "unsure")

    def test_unknown_values_are_left_for_the_existing_validation(self):
        self.assertEqual(canonical_enum("banana", SEVERITIES), "banana")
        self.assertEqual(verdict_of("something else"), "something-else")
        self.assertEqual(planning.enum_key("banana", ("low", "high")), "banana")


class TranslatedOutputSurvivesReviewAndValidationTests(unittest.TestCase):
    def test_chinese_review_is_canonical_and_introduced_findings_stay_in_scope(self):
        report = {
            "verdict": "拒绝", "change_risk": "中", "evidence": "检查了完整差异",
            "findings": [{
                "attribution": "引入", "severity": "主要", "status": "打开", "disposition": "已评估",
                "impact": "降级——结果错误", "likelihood": "罕见",
                "evidence-strength": "静态推理", "source-trust": "代码中已确认",
                "location": "src/sofa/example.py function", "scenario": "场景",
                "expected": "预期", "observed": "实际", "evidence": "证据", "fix": "修复",
            }],
        }
        promoter = Promoter.__new__(Promoter)
        decision, in_scope, out_of_scope = promoter.decide({"p": report}, ["p"])
        self.assertEqual(decision, "rework")
        self.assertEqual(report["verdict"], "reject")
        self.assertEqual(report["change_risk"], "medium")
        self.assertEqual(len(in_scope), 1)
        self.assertEqual(out_of_scope, {})
        finding = next(iter(in_scope.values()))
        self.assertEqual(finding["attribution"], "introduced")
        self.assertEqual(finding["severity"], "major")
        self.assertEqual(finding["status"], "open")
        self.assertEqual(finding["evidence-strength"], "static-reasoning")
        self.assertEqual(finding["source-trust"], "confirmed-in-code")

    def test_promoter_finding_and_status_canonicalize_chinese_fields(self):
        promoter = Promoter.__new__(Promoter)
        finding = promoter.finding({"attribution": "引入", "severity": "严重", "status": "打开",
                                    "location": "src/x.py f", "scenario": "s"})
        self.assertEqual(finding["attribution"], "introduced")
        self.assertEqual(finding["severity"], "critical")
        self.assertEqual(finding["status"], "open")
        self.assertEqual(finding_status({"status": "已处理"}), "addressed")
        self.assertEqual(finding_status({"status": "跟进"}), "follow-up")
        self.assertEqual(finding_status({"fix": "已修复此缺陷"}), "addressed")

    def test_delivery_result_accepts_chinese_review_and_verify_done_enums(self):
        text = json.dumps({
            "verdict": "拒绝", "change_risk": "高", "evidence": "检查完毕",
            "findings": [{"attribution": "引入", "severity": "主要", "status": "打开",
                          "location": "src/a.py f", "scenario": "s", "expected": "e",
                          "observed": "o", "evidence": "ev", "fix": "f"}],
            "retrospective": {"fit": "好"},
            "handover": {"done": "完", "remains": "无", "next": "无", "decided": "无",
                         "invariants": "无", "verified": "无", "assumed": "无"},
        }, ensure_ascii=False)
        out = runner.result(text, {"step": "adversarial-review", "delivery": True})
        self.assertEqual(out["verdict"], "reject")
        self.assertEqual(out["change_risk"], "high")
        self.assertEqual(out["findings"][0]["attribution"], "introduced")
        self.assertEqual(out["findings"][0]["severity"], "major")
        self.assertEqual(out["findings"][0]["status"], "open")
        validate_model_output("adversarial-review", out, {"metadata": {"sofa": {}}}, {})

        verify_text = json.dumps({
            "integrity": "传感器完好",
            "criteria": [{"id": "C1", "verdict": "通过", "evidence": "全部通过"}],
            "retrospective": {}, "handover": {},
        }, ensure_ascii=False)
        verify = runner.result(verify_text, {"step": "verify-done", "delivery": True})
        self.assertEqual(verify["integrity"], "sensors-intact")
        self.assertEqual(verify["criteria"][0]["verdict"], "pass")
        validate_model_output("verify-done", verify,
                              {"metadata": {"sofa": {"done_criteria": [{"id": "C1"}]}}}, {})

    def test_step_output_normalizes_protection_referee_conflict_reproduce_and_planning(self):
        self.assertEqual(verdict_of("受保护"), "protected")
        self.assertEqual(verdict_of("新增后受保护"), "protected-after-additions")
        self.assertEqual(verdict_of("未受保护"), "unprotected-with-reasons")
        self.assertEqual(canonicalize_step_output("referee", {"decision": "重试"})["decision"], "retry")
        self.assertEqual(canonicalize_step_output("merge-conflict", {"outcome": "无法解决"})["outcome"],
                         "unresolvable")
        self.assertEqual(canonicalize_step_output("reproduce", {"decision": "未复现",
                                                                "not_reproduced_kind": "缺少信息"})["decision"],
                         "not-reproduced")
        classify = canonicalize_step_output("classify", {"assessment": {
            "impact": "降级", "likelihood": "罕见", "severity": "主要", "change_risk": "高",
            "reversibility": "易于回滚", "cost_band": "中", "priority": "紧急",
            "source_trust": "代码中已确认", "evidence_strength": "静态推理", "disposition": "已评估",
        }})
        assessment = classify["assessment"]
        self.assertEqual((assessment["impact"], assessment["likelihood"], assessment["severity"]),
                         ("degraded", "rare", "major"))
        self.assertEqual((assessment["change_risk"], assessment["reversibility"], assessment["priority"]),
                         ("high", "readily-reversible", "urgent"))
        self.assertEqual(planning.enum_key("高", RISK_LEVELS), "high")
        self.assertIn("machine tokens", runner.INPUT_GUIDANCE)


if __name__ == "__main__":
    unittest.main()
