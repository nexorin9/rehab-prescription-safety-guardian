"""康复处方安全卫士 - 多维度风险评分器

基于违规记录列表，计算综合风险评分，生成风险说明。

Usage:
    scorer = RiskScorer()
    score = scorer.calculate_risk_score(violations)
    level = scorer.get_risk_level(score)
    factors = scorer.get_contributing_factors(violations)
    explanation = scorer.generate_risk_explanation(violations)
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any, Tuple
from collections import Counter

try:
    from .rules_engine import RuleViolation
except ImportError:
    from rules_engine import RuleViolation

logger = logging.getLogger(__name__)


# 严重程度数值映射
SEVERITY_SCORES = {
    "critical": 10,
    "high": 7,
    "medium": 4,
    "low": 1,
}

# 违规类型权重
VIOLATION_TYPE_WEIGHTS = {
    "forbidden_pair": 1.5,       # 禁忌互斥风险最高
    "cross_forbidden": 1.3,      # 跨技术互斥次之
    "timing_window": 1.2,        # 时间窗口违规
    "parameter_bound": 1.0,      # 参数超界相对可控
}

# 风险等级阈值
RISK_LEVEL_THRESHOLDS = {
    "极高": 50,
    "高": 30,
    "中": 15,
    "低": 0,
}

# 风险等级颜色（用于HTML报告）
RISK_LEVEL_COLORS = {
    "极高": "#dc2626",  # 红色
    "高": "#ea580c",    # 橙色
    "中": "#ca8a04",    # 黄色
    "低": "#16a34a",    # 绿色
}


@dataclass
class RiskScoreResult:
    """风险评分结果

    Attributes:
        total_score: 综合风险评分
        risk_level: 风险等级（低/中/高/极高）
        severity_breakdown: 严重程度分解
        type_breakdown: 违规类型分解
        top_factors: 主要风险贡献因子
        recommendation: 处置建议
        explanation: 风险说明文本
    """
    total_score: float
    risk_level: str
    severity_breakdown: Dict[str, int] = field(default_factory=dict)
    type_breakdown: Dict[str, int] = field(default_factory=dict)
    top_factors: List[Dict[str, Any]] = field(default_factory=list)
    recommendation: str = ""
    explanation: str = ""


class RiskScorer:
    """多维度风险评分器

    基于违规记录的多维度分析，计算综合风险评分。

    评分维度：
    1. 严重程度（critical/high/medium/low）
    2. 违规类型（禁忌互斥/跨技术互斥/时间窗口/参数超界）
    3. 频次（同类违规重复次数）
    4. 参数偏离度（参数超界的偏离程度）
    """

    def __init__(self):
        """初始化风险评分器"""
        pass

    def calculate_risk_score(
        self,
        violations: List[RuleViolation],
        weight_by_type: bool = True
    ) -> float:
        """计算综合风险评分

        Args:
            violations: 规则违规记录列表
            weight_by_type: 是否按违规类型加权

        Returns:
            综合风险评分（0-100）
        """
        if not violations:
            return 0.0

        total_score = 0.0

        # 按严重程度和类型加权计分
        seen_violations: Dict[str, float] = {}  # 用于频次折扣

        for v in violations:
            base_score = SEVERITY_SCORES.get(v.severity, 4)

            # 按违规类型加权
            if weight_by_type:
                type_weight = VIOLATION_TYPE_WEIGHTS.get(v.violation_type, 1.0)
                base_score *= type_weight

            # 频次折扣：同类违规出现越多，单次分值降低（边际递减）
            violation_key = f"{v.violation_type}:{v.technique_id}:{v.contraindication_id or ''}"
            if violation_key in seen_violations:
                # 第2次起折扣90%，第3次起折扣80%，以此类推
                count = seen_violations[violation_key]
                discount = max(0.5, 1.0 - (count * 0.1))
                base_score *= discount
                seen_violations[violation_key] += 1
            else:
                seen_violations[violation_key] = 1

            # 参数偏离度附加分
            if v.violation_type == "parameter_bound" and v.parameter_value and v.parameter_bound:
                deviation_score = self._calculate_parameter_deviation_score(v)
                base_score += deviation_score

            total_score += base_score

        # 归一化到 0-100
        normalized_score = min(100.0, total_score)
        return round(normalized_score, 1)

    def _calculate_parameter_deviation_score(self, violation: RuleViolation) -> float:
        """计算参数偏离度附加分

        Args:
            violation: 参数边界违规记录

        Returns:
            附加分数（0-10）
        """
        if not violation.parameter_value or not violation.parameter_bound:
            return 0.0

        try:
            actual = float(violation.parameter_value)
            # 从 parameter_bound 提取上限值，如 "最大4.0bar"
            bound_str = violation.parameter_bound
            # 简单解析：提取数字部分
            import re
            numbers = re.findall(r"[-+]?\d*\.?\d+", bound_str)
            if not numbers:
                return 0.0

            if "最小" in bound_str:
                max_val = float(numbers[0])
                if actual < max_val:
                    deviation = (max_val - actual) / max_val
                else:
                    return 0.0
            else:
                max_val = float(numbers[0])
                if actual > max_val:
                    deviation = (actual - max_val) / max_val
                else:
                    return 0.0

            # 偏离度映射到 0-10
            deviation_score = min(10.0, deviation * 20)
            return deviation_score
        except (ValueError, IndexError):
            return 0.0

    def get_risk_level(self, score: float) -> str:
        """将评分映射为风险等级

        Args:
            score: 综合风险评分

        Returns:
            风险等级：极高/高/中/低
        """
        if score >= RISK_LEVEL_THRESHOLDS["极高"]:
            return "极高"
        elif score >= RISK_LEVEL_THRESHOLDS["高"]:
            return "高"
        elif score >= RISK_LEVEL_THRESHOLDS["中"]:
            return "中"
        else:
            return "低"

    def get_risk_color(self, level: str) -> str:
        """获取风险等级对应的颜色

        Args:
            level: 风险等级

        Returns:
            颜色代码（十六进制）
        """
        return RISK_LEVEL_COLORS.get(level, "#6b7280")

    def get_severity_breakdown(self, violations: List[RuleViolation]) -> Dict[str, int]:
        """获取严重程度分解

        Args:
            violations: 违规记录列表

        Returns:
            {severity: count} 字典
        """
        counter = Counter(v.severity for v in violations)
        return dict(counter)

    def get_type_breakdown(self, violations: List[RuleViolation]) -> Dict[str, int]:
        """获取违规类型分解

        Args:
            violations: 违规记录列表

        Returns:
            {violation_type: count} 字典
        """
        counter = Counter(v.violation_type for v in violations)
        return dict(counter)

    def get_contributing_factors(
        self,
        violations: List[RuleViolation],
        top_n: int = 5
    ) -> List[Dict[str, Any]]:
        """获取主要风险贡献因子

        Args:
            violations: 违规记录列表
            top_n: 返回前N个主要因子

        Returns:
            风险贡献因子列表
        """
        if not violations:
            return []

        # 按严重程度和频次计算贡献度
        factor_scores: Dict[str, Dict[str, Any]] = {}

        for v in violations:
            key = f"{v.technique_name}|{v.contraindication_name or v.violation_type}"

            if key not in factor_scores:
                factor_scores[key] = {
                    "technique_name": v.technique_name,
                    "contraindication_name": v.contraindication_name or "",
                    "violation_type": v.violation_type,
                    "max_severity": v.severity,
                    "count": 0,
                    "score": 0.0,
                }

            factor_scores[key]["count"] += 1
            factor_scores[key]["score"] += SEVERITY_SCORES.get(v.severity, 4)

            # 更新最高严重程度
            if SEVERITY_SCORES.get(v.severity, 0) > SEVERITY_SCORES.get(
                factor_scores[key]["max_severity"], 0
            ):
                factor_scores[key]["max_severity"] = v.severity

        # 排序并返回Top N
        sorted_factors = sorted(
            factor_scores.values(),
            key=lambda x: (x["score"], x["count"]),
            reverse=True
        )

        # 添加风险描述
        for factor in sorted_factors[:top_n]:
            factor["risk_description"] = self._describe_factor(factor)

        return sorted_factors[:top_n]

    def _describe_factor(self, factor: Dict[str, Any]) -> str:
        """描述单个风险因子

        Args:
            factor: 风险因子信息

        Returns:
            人类可读的风险描述
        """
        tech = factor["technique_name"]
        ci = factor["contraindication_name"]
        vtype = factor["violation_type"]
        count = factor["count"]
        severity = factor["max_severity"]

        type_names = {
            "forbidden_pair": "禁忌互斥",
            "cross_forbidden": "跨技术互斥",
            "timing_window": "时间窗口违规",
            "parameter_bound": "参数超界",
        }
        type_name = type_names.get(vtype, vtype)

        if ci:
            desc = f"{tech} × {ci}（{type_name}，{severity}级）"
        else:
            desc = f"{tech}（{type_name}，{severity}级）"

        if count > 1:
            desc += f"，重复{count}次"

        return desc

    def generate_risk_explanation(
        self,
        violations: List[RuleViolation],
        include_recommendation: bool = True
    ) -> str:
        """生成风险说明文本（纯模板生成，无LLM）

        Args:
            violations: 违规记录列表
            include_recommendation: 是否包含处置建议

        Returns:
            风险说明文本
        """
        if not violations:
            return "该处方未发现明显风险点，建议按常规方案执行。"

        # 计算评分和等级
        score = self.calculate_risk_score(violations)
        level = self.get_risk_level(score)
        severity_breakdown = self.get_severity_breakdown(violations)
        type_breakdown = self.get_type_breakdown(violations)
        top_factors = self.get_contributing_factors(violations, top_n=3)

        # 构建说明文本
        lines = []

        # 标题
        level_icons = {"极高": "⚠️", "高": "🔴", "中": "🟡", "低": "🟢"}
        icon = level_icons.get(level, "⚪")
        lines.append(f"{icon} 风险等级：【{level}】（评分: {score}分）")

        # 风险概述
        total = len(violations)
        critical_count = severity_breakdown.get("critical", 0)
        high_count = severity_breakdown.get("high", 0)

        if level in ("极高", "高"):
            lines.append(f"\n该处方存在 {total} 项风险点，其中 critical 级别 {critical_count} 项，high 级别 {high_count} 项。")
        elif level == "中":
            lines.append(f"\n该处方存在 {total} 项需要注意的风险点。")
        else:
            lines.append(f"\n该处方存在 {total} 项低风险点。")

        # 主要风险因子
        if top_factors:
            lines.append("\n主要风险因子：")
            for i, factor in enumerate(top_factors, 1):
                lines.append(f"  {i}. {factor['risk_description']}")

        # 分类型说明
        if type_breakdown:
            lines.append("\n风险类型分布：")
            type_names = {
                "forbidden_pair": "禁忌互斥",
                "cross_forbidden": "跨技术互斥",
                "timing_window": "时间窗口",
                "parameter_bound": "参数超界",
            }
            for vtype, count in sorted(type_breakdown.items(), key=lambda x: -x[1]):
                type_name = type_names.get(vtype, vtype)
                lines.append(f"  - {type_name}：{count}项")

        # 处置建议
        if include_recommendation:
            recommendation = self._generate_recommendation(level, violations)
            lines.append(f"\n处置建议：{recommendation}")

        return "\n".join(lines)

    def _generate_recommendation(self, level: str, violations: List[RuleViolation]) -> str:
        """生成处置建议

        Args:
            level: 风险等级
            violations: 违规记录列表

        Returns:
            处置建议文本
        """
        if level == "极高":
            return "立即拦截，请主治医师重新评估处方后方可执行。"
        elif level == "高":
            return "建议临床药师复核确认，必要时与开方医师沟通调整。"
        elif level == "中":
            return "建议关注相关风险点，密切观察患者反应。"
        else:
            return "按常规方案执行，治疗过程中注意监测患者反应。"

    def score_and_explain(
        self,
        violations: List[RuleViolation]
    ) -> RiskScoreResult:
        """综合评分与说明

        一次调用完成所有分析，适合完整报告生成。

        Args:
            violations: 违规记录列表

        Returns:
            RiskScoreResult 对象
        """
        if not violations:
            return RiskScoreResult(
                total_score=0.0,
                risk_level="低",
                explanation="该处方未发现明显风险点，建议按常规方案执行。"
            )

        score = self.calculate_risk_score(violations)
        level = self.get_risk_level(score)
        severity_breakdown = self.get_severity_breakdown(violations)
        type_breakdown = self.get_type_breakdown(violations)
        top_factors = self.get_contributing_factors(violations, top_n=5)
        recommendation = self._generate_recommendation(level, violations)
        explanation = self.generate_risk_explanation(violations)

        return RiskScoreResult(
            total_score=score,
            risk_level=level,
            severity_breakdown=severity_breakdown,
            type_breakdown=type_breakdown,
            top_factors=top_factors,
            recommendation=recommendation,
            explanation=explanation,
        )

    def to_dict(self, result: RiskScoreResult) -> Dict[str, Any]:
        """将评分结果转换为字典

        Args:
            result: RiskScoreResult 对象

        Returns:
            字典格式
        """
        return {
            "total_score": result.total_score,
            "risk_level": result.risk_level,
            "risk_color": self.get_risk_color(result.risk_level),
            "severity_breakdown": result.severity_breakdown,
            "type_breakdown": result.type_breakdown,
            "top_factors": result.top_factors,
            "recommendation": result.recommendation,
            "explanation": result.explanation,
        }


# 便捷函数
def assess_risk(violations: List[RuleViolation]) -> RiskScoreResult:
    """便捷函数：评估处方风险

    Args:
        violations: 规则违规记录列表

    Returns:
        RiskScoreResult 对象
    """
    scorer = RiskScorer()
    return scorer.score_and_explain(violations)


if __name__ == "__main__":
    # 简单测试
    logging.basicConfig(level=logging.INFO)

    # 创建测试违规
    test_violations = [
        RuleViolation(
            violation_type="forbidden_pair",
            technique_id="tech_001",
            technique_name="体外冲击波治疗",
            contraindication_id="ci_001",
            contraindication_name="骨折急性期",
            violated_rule="体外冲击波禁用于骨折急性期",
            evidence="体外冲击波治疗",
            severity="critical",
            message="【CRITICAL】体外冲击波治疗 禁用于 骨折急性期"
        ),
        RuleViolation(
            violation_type="parameter_bound",
            technique_id="tech_001",
            technique_name="体外冲击波治疗",
            parameter_name="强度",
            parameter_value="4.5",
            parameter_bound="最大4.0bar",
            violated_rule="冲击波强度不得超过4.0bar",
            evidence="强度4.5bar",
            severity="high",
            message="【参数超界】体外冲击波治疗 强度=4.5bar，超过安全上限 4.0bar"
        ),
    ]

    scorer = RiskScorer()

    print("=" * 60)
    print("风险评分测试")
    print("=" * 60)

    # 测试评分
    score = scorer.calculate_risk_score(test_violations)
    print(f"\n综合风险评分: {score}")

    # 测试等级
    level = scorer.get_risk_level(score)
    print(f"风险等级: {level}")

    # 测试分解
    severity = scorer.get_severity_breakdown(test_violations)
    print(f"严重程度分解: {severity}")

    type_breakdown = scorer.get_type_breakdown(test_violations)
    print(f"违规类型分解: {type_breakdown}")

    # 测试贡献因子
    factors = scorer.get_contributing_factors(test_violations)
    print(f"主要风险因子: {factors}")

    # 测试说明
    explanation = scorer.generate_risk_explanation(test_violations)
    print(f"\n风险说明:\n{explanation}")

    # 测试综合评分
    print("\n" + "=" * 60)
    print("综合评分结果测试")
    print("=" * 60)
    result = scorer.score_and_explain(test_violations)
    print(f"评分结果: {scorer.to_dict(result)}")

    # 测试空列表
    print("\n" + "=" * 60)
    print("空列表测试")
    print("=" * 60)
    empty_result = scorer.score_and_explain([])
    print(f"空列表评分结果: total_score={empty_result.total_score}, level={empty_result.risk_level}")
    print(f"说明: {empty_result.explanation}")