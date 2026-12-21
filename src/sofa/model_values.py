"""Canonical English enum tokens for model-authored step answers.

Models may write human prose in any language, but the step contracts and routing predicates
compare machine tokens (verdict, change_risk, attribution, severity, status, ...). Normalize
recognized translations back onto those canonical tokens before validation or projection so a
non-English answer cannot silently drop, misclassify, or lose a required finding field.
"""

from __future__ import annotations

import re

RISK_LEVELS = ("low", "medium", "high", "extreme")
SEVERITIES = ("trivial", "minor", "major", "critical", "unknown")
ATTRIBUTIONS = ("introduced", "newly-exposed", "pre-existing-unrelated")
FINDING_STATUSES = ("open", "addressed", "follow-up")
IMPACT_LEVELS = ("blocked", "degraded", "indirect", "prospective-benefit", "wrong-result",
                 "not-applicable", "unknown")
LIKELIHOOD_LEVELS = ("always", "regular", "once", "rare", "unknown")
EVIDENCE_STRENGTHS = ("confirmed-by-check", "static-reasoning", "hypothesis", "unknown")
SOURCE_TRUSTS = ("confirmed-in-code", "reported-only", "unknown")
DISPOSITIONS = ("assessed", "clarification-needed", "context-only", "evidence-needed", "not-worth-it")
WORK_CLASSES = ("defect", "enhancement", "refactoring", "ktlo", "operations", "other", "unknown")
REVERSIBILITIES = ("readily-reversible", "coordinated", "one-way", "not-applicable", "unknown")
COST_BANDS = ("s", "m", "l", "xl")
PRIORITIES = ("urgent", "high", "normal", "low", "backlog", "unknown")
REVIEW_VERDICTS = ("LGTM", "reject", "blocked")
PROTECTION_VERDICTS = ("protected", "protected-after-additions", "unprotected-with-reasons")
CRITERION_KINDS = ("executable", "checklist")
CRITERION_VERDICTS = ("pass", "fail", "unverifiable")
INTEGRITIES = ("sensors-intact", "sensors-touched", "out-of-scope")
REFEREE_DECISIONS = ("allow_exception", "retry", "park")
CONFLICT_OUTCOMES = ("resolved", "rework", "unresolvable")
REPRODUCE_STATUSES = ("reproduced", "not-reproduced", "missing-information", "environment-mismatch",
                      "not-in-current-build")
DEDUPE_DECISIONS = ("unique", "duplicate", "unresolved")
BISECT_DECISIONS = ("blamed", "not-determinable")
REPORT_CHOICES = ("yes", "no", "unsure")

_ASSESSMENT_FIELDS = {
    "impact": IMPACT_LEVELS,
    "likelihood": LIKELIHOOD_LEVELS,
    "severity": SEVERITIES,
    "change_risk": RISK_LEVELS,
    "reversibility": REVERSIBILITIES,
    "cost_band": COST_BANDS,
    "priority": PRIORITIES,
    "source_trust": SOURCE_TRUSTS,
    "source-trust": SOURCE_TRUSTS,
    "evidence_strength": EVIDENCE_STRENGTHS,
    "evidence-strength": EVIDENCE_STRENGTHS,
    "disposition": DISPOSITIONS,
    "work_class": WORK_CLASSES,
}

# Canonical token -> accepted spellings/translations. English synonyms and Chinese forms cover the
# observed model drift; canonical spellings themselves are checked first by canonical_enum.
_ALIASES = {
    "LGTM": ("lgtm", "looks good to me", "looks good", "accept", "accepted", "approved", "通过", "接受", "批准", "认可", "可合并"),
    "reject": ("reject", "rejected", "拒绝", "驳回", "不同意", "不通过", "需返工", "返工"),
    "blocked": ("blocked", "block", "阻塞", "阻止", "受阻", "阻断", "无法继续", "阻塞中", "无法判断", "证据不足", "信息不足", "待定"),
    "low": ("low", "低", "低风险", "较小", "小"),
    "medium": ("medium", "med", "中", "中等", "中等风险", "中等风险等级"),
    "high": ("high", "高", "高风险", "较高", "大"),
    "extreme": ("extreme", "极高", "极高风险", "极端", "极端风险", "最高", "最大"),
    "trivial": ("trivial", "琐碎", "微不足道", "极小", "可忽略", "微小的"),
    "minor": ("minor", "次要", "轻微", "小问题", "较小的"),
    "major": ("major", "主要", "较大", "重大问题", "重要"),
    "critical": ("critical", "关键", "致命", "严重", "危急", "紧急"),
    "unknown": ("unknown", "未知", "不清楚", "不确定", "无法判断"),
    "introduced": ("introduced", "introduce", "引入", "本次引入", "新引入", "由本变更引入", "该变更引入", "新增引入", "新造成的"),
    "newly-exposed": ("newly-exposed", "newly exposed", "新暴露", "新近暴露", "新触发", "新暴露的"),
    "pre-existing-unrelated": ("pre-existing-unrelated", "pre-existing unrelated", "预先存在无关", "先前存在无关", "既有无关", "原本存在", "之前存在", "与本次无关", "历史遗留", "既有问题"),
    "open": ("open", "打开", "开放", "未解决", "未处理", "待处理", "开启"),
    "addressed": ("addressed", "已处理", "已解决", "已修复", "关闭", "已关闭", "已完成", "处理完成"),
    "follow-up": ("follow-up", "followup", "跟进", "后续", "后续处理", "另案", "另行处理", "已另案", "已作为后续"),
    "degraded": ("degraded", "降级", "退化", "受损", "性能下降"),
    "indirect": ("indirect", "间接", "间接影响"),
    "prospective-benefit": ("prospective-benefit", "prospective benefit", "预期收益", "潜在收益", "前瞻性收益"),
    "wrong-result": ("wrong-result", "wrong result", "错误结果", "错误输出", "结果错误"),
    "not-applicable": ("not-applicable", "not applicable", "n/a", "不适用", "无"),
    "always": ("always", "总是", "始终", "一直", "必然"),
    "regular": ("regular", "经常", "规律", "定期", "时常"),
    "once": ("once", "一次", "偶尔", "一次性", "仅一次"),
    "rare": ("rare", "罕见", "很少", "稀有", "少见"),
    "confirmed-by-check": ("confirmed-by-check", "confirmed by check", "执行检查确认", "检查确认", "已由检查确认", "通过检查确认"),
    "static-reasoning": ("static-reasoning", "static reasoning", "静态推理", "静态分析", "静态推理得出"),
    "hypothesis": ("hypothesis", "假设", "推测", "假说"),
    "confirmed-in-code": ("confirmed-in-code", "confirmed in code", "代码中已确认", "代码确认", "已在代码中确认"),
    "reported-only": ("reported-only", "reported only", "仅报告", "仅报告者", "仅转述"),
    "assessed": ("assessed", "已评估", "已判定", "评估", "已分析"),
    "clarification-needed": ("clarification-needed", "clarification needed", "需要澄清", "需澄清", "需要说明"),
    "context-only": ("context-only", "context only", "仅上下文", "仅背景", "仅供背景"),
    "evidence-needed": ("evidence-needed", "evidence needed", "需要证据", "缺少证据", "证据不足"),
    "not-worth-it": ("not-worth-it", "not worth it", "不值得", "价值不足", "不划算"),
    "defect": ("defect", "缺陷", "故障", "错误", "bug"),
    "enhancement": ("enhancement", "增强", "改进", "功能增强"),
    "refactoring": ("refactoring", "重构"),
    "ktlo": ("ktlo", "持续维护", "运维必要"),
    "operations": ("operations", "运维", "操作"),
    "other": ("other", "其他", "其它"),
    "readily-reversible": ("readily-reversible", "readily reversible", "易于回滚", "可轻易逆转", "容易恢复", "可逆"),
    "coordinated": ("coordinated", "需要协调", "协调", "协调回滚"),
    "one-way": ("one-way", "one way", "单向", "不可逆", "一次性"),
    "s": ("s", "small", "小", "小型", "简单"),
    "m": ("m", "medium", "中", "中等", "中型"),
    "l": ("l", "large", "大", "大型", "较大"),
    "xl": ("xl", "extra-large", "extra large", "特大", "超大", "极大"),
    "urgent": ("urgent", "紧急", "紧迫", "最高优先级", "特急"),
    "normal": ("normal", "正常", "普通", "一般"),
    "backlog": ("backlog", "积压", "待办", "最低"),
    "protected": ("protected", "受保护", "已保护", "有保护"),
    "protected-after-additions": ("protected-after-additions", "protected after additions", "protected with additions",
                                  "protected-with-additions", "受保护-新增", "新增后受保护", "受保护（新增后）",
                                  "已保护并新增测试"),
    "unprotected-with-reasons": ("unprotected-with-reasons", "unprotected", "未受保护", "无保护", "没有保护", "缺少保护"),
    "executable": ("executable", "可执行", "执行型"),
    "checklist": ("checklist", "检查清单", "清单"),
    "pass": ("pass", "passed", "通过", "成功", "合格", "已验证"),
    "fail": ("fail", "failed", "失败", "未通过", "不合格"),
    "unverifiable": ("unverifiable", "cannot verify", "无法验证", "不可验证", "无法核实"),
    "sensors-intact": ("sensors-intact", "sensors intact", "传感器完好", "传感器完整", "未改动传感器"),
    "sensors-touched": ("sensors-touched", "sensors touched", "传感器被改动", "改动传感器", "传感器变更"),
    "out-of-scope": ("out-of-scope", "out of scope", "超出范围", "范围之外", "不在范围内"),
    "allow_exception": ("allow_exception", "allow exception", "允许例外", "例外批准", "批准例外"),
    "retry": ("retry", "重试", "再试"),
    "park": ("park", "搁置", "暂缓", "停放"),
    "resolved": ("resolved", "解决", "已解决", "已解决冲突", "修复"),
    "rework": ("rework", "返工", "重做"),
    "unresolvable": ("unresolvable", "无法解决", "不可解决", "无法处理"),
    "reproduced": ("reproduced", "已复现", "复现", "重现"),
    "not-reproduced": ("not-reproduced", "not reproduced", "未复现", "无法复现"),
    "missing-information": ("missing-information", "missing information", "缺少信息", "信息缺失"),
    "environment-mismatch": ("environment-mismatch", "environment mismatch", "环境不匹配", "环境不一致"),
    "not-in-current-build": ("not-in-current-build", "not in current build", "当前构建中不存在", "不在当前构建"),
    "unique": ("unique", "唯一", "不重复", "独立"),
    "duplicate": ("duplicate", "重复", "重复项"),
    "unresolved": ("unresolved", "未解决", "无法确定", "不确定"),
    "blamed": ("blamed", "归因", "已归因", "找到引入", "有责任"),
    "not-determinable": ("not-determinable", "not determinable", "无法确定", "不可确定", "无法归因"),
    "yes": ("yes", "是", "有"),
    "no": ("no", "否", "没有", "无"),
    "unsure": ("unsure", "不确定", "不清楚", "未知"),
}

_SEPARATORS = re.compile(r"[\s:：,，;；。.!?—–]+")
_CJK = re.compile(r"[\u3400-\u9fff]")


def _variants(text):
    base = re.sub(r"\s+", " ", str(text or "").strip()).casefold()
    return {
        base,
        base.replace("-", " "),
        base.replace("_", " "),
        base.replace("_", "-"),
        base.replace("-", "_"),
    }


def canonical_enum(value, allowed):
    """Map an English or translated enum value onto its canonical allowed token when recognizable.

    Unrecognized values are returned unchanged so existing validation can refuse or conservatively
    normalize them; this helper never invents a value outside `allowed`.
    """
    if not isinstance(value, str):
        return value
    raw = value.strip()
    if raw in allowed:
        return raw
    folded = re.sub(r"\s+", " ", raw).casefold()
    token = _SEPARATORS.split(folded, maxsplit=1)[0]
    for canonical in allowed:
        if folded in _variants(canonical):
            return canonical
    for canonical in allowed:
        for alias in _ALIASES.get(canonical, ()):
            if folded in _variants(alias):
                return canonical
    for canonical in allowed:
        if token in _variants(canonical):
            return canonical
    for canonical in allowed:
        for alias in _ALIASES.get(canonical, ()):
            if token in _variants(alias):
                return canonical
    # A translated enum may be followed directly by descriptive prose without a separator.
    aliases = sorted(
        ((alias, canonical) for canonical in allowed for alias in _ALIASES.get(canonical, ())
         if _CJK.search(alias)),
        key=lambda item: len(item[0]), reverse=True)
    for alias, canonical in aliases:
        if len(alias) >= 2 and folded.startswith(alias.casefold()):
            return canonical
    return value


def canonicalize_finding_fields(finding):
    """Normalize a finding record's mutable machine-token fields in place."""
    if not isinstance(finding, dict):
        return finding
    for key in ("attribution", "severity", "status"):
        allowed = {"attribution": ATTRIBUTIONS, "severity": SEVERITIES,
                   "status": FINDING_STATUSES}[key]
        if key in finding:
            finding[key] = canonical_enum(finding[key], allowed)
    for key, allowed in _ASSESSMENT_FIELDS.items():
        if key in finding:
            finding[key] = canonical_enum(finding[key], allowed)
    return finding


def canonicalize_assessment_fields(value):
    if not isinstance(value, dict):
        return value
    for key, allowed in _ASSESSMENT_FIELDS.items():
        if key in value:
            value[key] = canonical_enum(value[key], allowed)
    return value


def _canonicalize_criteria(value, *, verdicts=None):
    if not isinstance(value, list):
        return
    for row in value:
        if not isinstance(row, dict):
            continue
        if "kind" in row:
            row["kind"] = canonical_enum(row["kind"], CRITERION_KINDS)
        if verdicts is not None and "verdict" in row:
            row["verdict"] = canonical_enum(row["verdict"], verdicts)
        canonicalize_assessment_fields(row)


def canonicalize_step_output(step, value):
    """Normalize machine-token fields of one parsed model answer in place."""
    if not isinstance(value, dict):
        return value
    canonicalize_assessment_fields(value)
    if isinstance(value.get("assessment"), dict):
        canonicalize_assessment_fields(value["assessment"])
    findings = value.get("findings")
    if isinstance(findings, list):
        for finding in findings:
            canonicalize_finding_fields(finding)
    _canonicalize_criteria(value.get("criteria"),
                           verdicts=CRITERION_VERDICTS if step == "verify-done" else None)
    for key in ("tasks", "issues", "refactorings"):
        if isinstance(value.get(key), list):
            for item in value[key]:
                canonicalize_assessment_fields(item)
                if isinstance(item, dict):
                    if isinstance(item.get("assessment"), dict):
                        canonicalize_assessment_fields(item["assessment"])
                    _canonicalize_criteria(item.get("criteria"))
    if isinstance(value.get("retrospective"), dict) and "cheaper" in value["retrospective"]:
        value["retrospective"]["cheaper"] = canonical_enum(
            value["retrospective"]["cheaper"], REPORT_CHOICES)
    if step == "dedupe":
        value["decision"] = canonical_enum(value.get("decision"), DEDUPE_DECISIONS)
    elif step == "bisect-blame":
        value["decision"] = canonical_enum(value.get("decision"), BISECT_DECISIONS)
        if "attribution" in value:
            value["attribution"] = canonical_enum(value["attribution"], ATTRIBUTIONS)
    elif step == "reproduce":
        if "status" in value:
            value["status"] = canonical_enum(value["status"], REPRODUCE_STATUSES)
        if "decision" in value:
            value["decision"] = canonical_enum(value["decision"], ("reproduced", "not-reproduced"))
        if "not_reproduced_kind" in value:
            value["not_reproduced_kind"] = canonical_enum(
                value["not_reproduced_kind"],
                ("missing-information", "environment-mismatch", "not-in-current-build"))
    elif step == "risk-audit":
        if "change_risk" in value:
            value["change_risk"] = canonical_enum(value["change_risk"], RISK_LEVELS)
    elif step == "protect-tests":
        if "verdict" in value:
            value["verdict"] = canonical_enum(value["verdict"], PROTECTION_VERDICTS)
    elif step == "verify-done":
        if "integrity" in value:
            value["integrity"] = canonical_enum(value["integrity"], INTEGRITIES)
    elif step == "referee":
        if "decision" in value:
            value["decision"] = canonical_enum(value["decision"], REFEREE_DECISIONS)
    elif step == "merge-conflict":
        if "outcome" in value:
            value["outcome"] = canonical_enum(value["outcome"], CONFLICT_OUTCOMES)
    elif step == "adversarial-review":
        if "verdict" in value:
            value["verdict"] = canonical_enum(value["verdict"], REVIEW_VERDICTS)
        if "change_risk" in value:
            value["change_risk"] = canonical_enum(value["change_risk"], RISK_LEVELS)
    return value
