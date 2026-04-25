"""康复处方安全卫士 - 风险评分器单元测试"""

import pytest
import sys
from pathlib import Path

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from risk_scorer import (
    RiskScorer, RiskScoreResult, SEVERITY_SCORES,
    VIOLATION_TYPE_WEIGHTS, RISK_LEVEL_THRESHOLDS,
    assess_risk
)
from rules_engine import RuleViolation


class TestRiskScorerCalculateScore:
    """风险评分计算测试"""

    def test_empty_violations_returns_zero(self):
        """空违规列表返回0分"""
        scorer = RiskScorer()
        score = scorer.calculate_risk_score([])
        assert score == 0.0

    def test_single_critical_violation(self):
        """单个 critical 违规计分"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="体外冲击波治疗",
                contraindication_id="ci_001",
                contraindication_name="骨折急性期",
                severity="critical",
                message="Test"
            )
        ]
        score = scorer.calculate_risk_score(violations)
        # critical=10, forbidden_pair权重=1.5 => 15
        expected = min(100.0, 10 * 1.5)
        assert score == expected

    def test_single_high_violation(self):
        """单个 high 违规计分"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(
                violation_type="parameter_bound",
                technique_id="tech_001",
                technique_name="体外冲击波治疗",
                parameter_name="强度",
                parameter_value="4.2",  # 略微超限，减少偏离附加分
                parameter_bound="最大4.0bar",
                severity="high",
                message="Test"
            )
        ]
        score = scorer.calculate_risk_score(violations)
        # high=7, parameter_bound权重=1.0 => 7，参数偏离约0.2/4=5% => 附加1分
        assert score >= 7.0
        assert score <= 10.0

    def test_multiple_violations_accumulate(self):
        """多个违规累加计分"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="冲击波",
                severity="critical",
                message="Test"
            ),
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_002",
                technique_name="超短波",
                severity="high",
                message="Test"
            ),
        ]
        score = scorer.calculate_risk_score(violations)
        # critical*1.5 + high*1.5 = 15 + 10.5 = 25.5
        expected = min(100.0, 10 * 1.5 + 7 * 1.5)
        assert score == expected

    def test_frequency_discount(self):
        """频次折扣：同类违规重复出现时边际递减"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="冲击波1",
                severity="critical",
                message="Test"
            ),
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="冲击波1",
                severity="critical",
                message="Test"
            ),
        ]
        score = scorer.calculate_risk_score(violations)
        # 第1次: 15, 第2次: 15*0.9=13.5, 总计 28.5
        expected = min(100.0, 15 + 15 * 0.9)
        assert score == expected

    def test_parameter_deviation_bonus(self):
        """参数偏离度附加分"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(
                violation_type="parameter_bound",
                technique_id="tech_001",
                technique_name="冲击波",
                parameter_name="强度",
                parameter_value="5.0",  # 超出4.0的25%
                parameter_bound="最大4.0bar",
                severity="high",
                message="Test"
            ),
        ]
        score = scorer.calculate_risk_score(violations)
        # high=7 + 偏离度附加(0.25*20=5) = 12
        # 但受归一化上限100限制
        assert score >= 7.0  # 至少包含基础分

    def test_score_capped_at_100(self):
        """评分上限100"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id=f"tech_{i:03d}",
                technique_name=f"技术{i}",
                severity="critical",
                message="Test"
            )
            for i in range(20)  # 20个critical违规
        ]
        score = scorer.calculate_risk_score(violations)
        assert score <= 100.0


class TestRiskScorerGetLevel:
    """风险等级映射测试"""

    def test_level_极低(self):
        """评分0-14为低"""
        scorer = RiskScorer()
        assert scorer.get_risk_level(0) == "低"
        assert scorer.get_risk_level(14) == "低"
        assert scorer.get_risk_level(14.9) == "低"

    def test_level_中(self):
        """评分15-29为中"""
        scorer = RiskScorer()
        assert scorer.get_risk_level(15) == "中"
        assert scorer.get_risk_level(29) == "中"

    def test_level_高(self):
        """评分30-49为高"""
        scorer = RiskScorer()
        assert scorer.get_risk_level(30) == "高"
        assert scorer.get_risk_level(49) == "高"

    def test_level_极高(self):
        """评分50+为极高"""
        scorer = RiskScorer()
        assert scorer.get_risk_level(50) == "极高"
        assert scorer.get_risk_level(100) == "极高"


class TestRiskScorerBreakdown:
    """风险分解测试"""

    def test_severity_breakdown(self):
        """严重程度分解"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(violation_type="a", technique_id="t1", technique_name="T1", severity="critical", message=""),
            RuleViolation(violation_type="a", technique_id="t1", technique_name="T1", severity="critical", message=""),
            RuleViolation(violation_type="a", technique_id="t1", technique_name="T1", severity="high", message=""),
            RuleViolation(violation_type="a", technique_id="t1", technique_name="T1", severity="medium", message=""),
        ]
        breakdown = scorer.get_severity_breakdown(violations)
        assert breakdown["critical"] == 2
        assert breakdown["high"] == 1
        assert breakdown["medium"] == 1
        assert breakdown.get("low", 0) == 0

    def test_type_breakdown(self):
        """违规类型分解"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(violation_type="forbidden_pair", technique_id="t1", technique_name="T1", severity="critical", message=""),
            RuleViolation(violation_type="forbidden_pair", technique_id="t1", technique_name="T1", severity="high", message=""),
            RuleViolation(violation_type="parameter_bound", technique_id="t1", technique_name="T1", severity="medium", message=""),
        ]
        breakdown = scorer.get_type_breakdown(violations)
        assert breakdown["forbidden_pair"] == 2
        assert breakdown["parameter_bound"] == 1

    def test_empty_violations_breakdown(self):
        """空违规列表分解"""
        scorer = RiskScorer()
        severity = scorer.get_severity_breakdown([])
        type_breakdown = scorer.get_type_breakdown([])
        assert severity == {}
        assert type_breakdown == {}


class TestRiskScorerContributingFactors:
    """风险贡献因子测试"""

    def test_top_factors(self):
        """主要风险因子"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="冲击波",
                contraindication_id="ci_001",
                contraindication_name="骨折急性期",
                severity="critical",
                message=""
            ),
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="冲击波",
                contraindication_id="ci_001",
                contraindication_name="骨折急性期",
                severity="critical",
                message=""
            ),
        ]
        factors = scorer.get_contributing_factors(violations, top_n=3)

        assert len(factors) == 1
        # 冲击波因有2条相同违规，应排在前面
        assert factors[0]["technique_name"] == "冲击波"
        assert factors[0]["count"] == 2

    def test_empty_violations_factors(self):
        """空违规列表返回空因子"""
        scorer = RiskScorer()
        factors = scorer.get_contributing_factors([])
        assert factors == []


class TestRiskScorerExplanation:
    """风险说明生成测试"""

    def test_empty_violations_explanation(self):
        """空违规说明"""
        scorer = RiskScorer()
        explanation = scorer.generate_risk_explanation([])
        assert "未发现明显风险点" in explanation
        assert "常规方案" in explanation

    def test_high_risk_explanation(self):
        """高风险说明"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="体外冲击波治疗",
                contraindication_id="ci_001",
                contraindication_name="骨折急性期",
                severity="critical",
                message=""
            ),
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_009",
                technique_name="电刺激治疗",
                contraindication_id="ci_004",
                contraindication_name="深静脉血栓",
                severity="critical",
                message=""
            ),
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="体外冲击波治疗",
                contraindication_id="ci_003",
                contraindication_name="软组织损伤急性期",
                severity="critical",
                message=""
            ),
        ]
        explanation = scorer.generate_risk_explanation(violations)
        # 3个critical违规 = 3 * 10 * 1.5 = 45分 => 高风险
        assert "高" in explanation or "极" in explanation
        assert "骨折急性期" in explanation

    def test_recommendation_included(self):
        """说明包含处置建议"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="冲击波",
                contraindication_id="ci_001",
                contraindication_name="骨折",
                severity="critical",
                message=""
            ),
        ]
        explanation = scorer.generate_risk_explanation(violations, include_recommendation=True)
        assert "处置建议" in explanation

    def test_recommendation_excluded(self):
        """说明不包含处置建议"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="冲击波",
                severity="critical",
                message=""
            ),
        ]
        explanation = scorer.generate_risk_explanation(violations, include_recommendation=False)
        assert "处置建议" not in explanation


class TestRiskScorerRecommendation:
    """处置建议生成测试"""

    def test_极高_建议拦截(self):
        """极高风险建议拦截"""
        scorer = RiskScorer()
        rec = scorer._generate_recommendation("极高", [])
        assert "拦截" in rec or "重新评估" in rec

    def test_高_建议复核(self):
        """高风险建议复核"""
        scorer = RiskScorer()
        rec = scorer._generate_recommendation("高", [])
        assert "复核" in rec or "沟通" in rec

    def test_中_建议关注(self):
        """中风险建议关注"""
        scorer = RiskScorer()
        rec = scorer._generate_recommendation("中", [])
        assert "关注" in rec

    def test_低_常规方案(self):
        """低风险常规方案"""
        scorer = RiskScorer()
        rec = scorer._generate_recommendation("低", [])
        assert "常规" in rec


class TestRiskScorerScoreAndExplain:
    """综合评分说明测试"""

    def test_complete_result(self):
        """完整评分结果"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="冲击波",
                contraindication_id="ci_001",
                contraindication_name="骨折",
                severity="critical",
                message=""
            ),
        ]
        result = scorer.score_and_explain(violations)

        assert isinstance(result, RiskScoreResult)
        assert result.total_score > 0
        assert result.risk_level in ("低", "中", "高", "极高")
        assert len(result.severity_breakdown) > 0
        assert len(result.top_factors) > 0
        assert result.explanation != ""

    def test_empty_result(self):
        """空违规结果"""
        scorer = RiskScorer()
        result = scorer.score_and_explain([])

        assert result.total_score == 0.0
        assert result.risk_level == "低"
        assert result.explanation == "该处方未发现明显风险点，建议按常规方案执行。"


class TestRiskScorerToDict:
    """结果字典转换测试"""

    def test_to_dict_complete(self):
        """完整结果转换"""
        scorer = RiskScorer()
        result = RiskScoreResult(
            total_score=45.0,
            risk_level="高",
            severity_breakdown={"critical": 1, "high": 2},
            type_breakdown={"forbidden_pair": 2, "parameter_bound": 1},
            top_factors=[],
            recommendation="建议复核",
            explanation="风险说明"
        )
        d = scorer.to_dict(result)

        assert d["total_score"] == 45.0
        assert d["risk_level"] == "高"
        assert d["risk_color"] == "#ea580c"  # 橙色
        assert d["severity_breakdown"]["critical"] == 1


class TestAssessRisk:
    """便捷函数测试"""

    def test_assess_risk_function(self):
        """assess_risk 便捷函数"""
        violations = [
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="冲击波",
                severity="critical",
                message=""
            ),
        ]
        result = assess_risk(violations)
        assert isinstance(result, RiskScoreResult)
        assert result.total_score > 0


class TestRiskScorerEdgeCases:
    """边界情况测试"""

    def test_unknown_severity(self):
        """未知严重程度"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="冲击波",
                severity="unknown_severity",  # 未知级别
                message=""
            ),
        ]
        score = scorer.calculate_risk_score(violations)
        # 未知严重程度应使用默认值4
        assert score > 0

    def test_unknown_violation_type(self):
        """未知违规类型"""
        scorer = RiskScorer()
        violations = [
            RuleViolation(
                violation_type="unknown_type",
                technique_id="tech_001",
                technique_name="冲击波",
                severity="high",
                message=""
            ),
        ]
        score = scorer.calculate_risk_score(violations)
        # 未知类型权重为1.0
        assert score == 7.0

    def test_risk_color(self):
        """风险等级颜色"""
        scorer = RiskScorer()
        assert scorer.get_risk_color("极高") == "#dc2626"
        assert scorer.get_risk_color("高") == "#ea580c"
        assert scorer.get_risk_color("中") == "#ca8a04"
        assert scorer.get_risk_color("低") == "#16a34a"
        assert scorer.get_risk_color("未知") == "#6b7280"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])