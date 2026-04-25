"""康复处方安全卫士 - 规则引擎单元测试"""

import pytest
import sys
from pathlib import Path

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from rules_engine import (
    RulesEngine, RuleViolation, PrescriptionCheckContext
)
from knowledge_base import KnowledgeBaseLoader
from nlp_extractor import PrescriptionNLPExtractor, TechniqueEntry, DiagnosisEntry, TimingEntry


# 测试数据路径
DATA_DIR = Path(__file__).parent.parent.parent / "data"
KB_PATH = DATA_DIR / "knowledge_base.yaml"


@pytest.fixture
def kb_loader():
    """知识库加载器 fixture"""
    if not KB_PATH.exists():
        pytest.skip(f"知识库文件不存在: {KB_PATH}")

    kb = KnowledgeBaseLoader(str(KB_PATH))
    kb.load_yaml()
    return kb


@pytest.fixture
def rules_engine(kb_loader):
    """规则引擎 fixture"""
    return RulesEngine(kb_loader)


@pytest.fixture
def nlp_extractor(kb_loader):
    """NLP 提取器 fixture"""
    return PrescriptionNLPExtractor(kb_loader)


class TestRulesEngineSinglePrescription:
    """单处方互斥检测测试"""

    def test_fracture_acute_with_shockwave(self, rules_engine, nlp_extractor):
        """骨折急性期 + 冲击波 → 应检测到 critical 违规"""
        text = "患者左肱骨骨折急性期，行体外冲击波治疗，强度3.0bar"
        nlp_result = nlp_extractor.extract_all(text)
        prescription = PrescriptionCheckContext.from_nlp_result(nlp_result, raw_text=text)

        violations = rules_engine.check_single_prescription(prescription)

        assert len(violations) > 0
        # 应该有骨折相关违规
        ci_ids = [v.contraindication_id for v in violations if v.contraindication_id]
        assert "ci_001" in ci_ids  # 骨折急性期
        # 应该有冲击波相关违规
        tech_ids = [v.technique_id for v in violations]
        assert "tech_001" in tech_ids

    def test_normal_prescription_no_violation(self, rules_engine, nlp_extractor):
        """正常处方 → 无违规"""
        text = "患者右膝关节僵硬，行超声波治疗，强度1.5W/cm²，时间10分钟"
        nlp_result = nlp_extractor.extract_all(text)
        prescription = PrescriptionCheckContext.from_nlp_result(nlp_result, raw_text=text)

        violations = rules_engine.check_single_prescription(prescription)

        # 正常处方不应有互斥违规（但可能有参数超界等其他问题）
        # 这里主要检查不应该是 forbidden_pair 类型
        forbidden_pair_violations = [
            v for v in violations if v.violation_type == "forbidden_pair"
        ]
        assert len(forbidden_pair_violations) == 0

    def test_dvt_with_electrotherapy(self, rules_engine, nlp_extractor):
        """深静脉血栓 + 电刺激 → 应检测到 critical 违规"""
        text = "患者有深静脉血栓，行电刺激治疗，电流20mA"
        nlp_result = nlp_extractor.extract_all(text)
        prescription = PrescriptionCheckContext.from_nlp_result(nlp_result, raw_text=text)

        violations = rules_engine.check_single_prescription(prescription)

        assert len(violations) > 0
        ci_ids = [v.contraindication_id for v in violations if v.contraindication_id]
        assert "ci_004" in ci_ids  # 深静脉血栓
        tech_ids = [v.technique_id for v in violations]
        assert "tech_009" in tech_ids  # 电刺激

    def test_pacemaker_with_shortwave(self, rules_engine, nlp_extractor):
        """心脏起搏器 + 短波 → 应检测到 critical 违规"""
        text = "患者有心脏起搏器，行短波透热疗法，剂量50W"
        nlp_result = nlp_extractor.extract_all(text)
        prescription = PrescriptionCheckContext.from_nlp_result(nlp_result, raw_text=text)

        violations = rules_engine.check_single_prescription(prescription)

        assert len(violations) > 0
        ci_ids = [v.contraindication_id for v in violations if v.contraindication_id]
        assert "ci_006" in ci_ids  # 心脏起搏器


class TestRulesEngineParameterBounds:
    """参数边界检测测试"""

    def test_shockwave_intensity_over_max(self, rules_engine, nlp_extractor):
        """冲击波强度超限 → 应检测到参数边界违规"""
        text = "行体外冲击波治疗，强度4.5bar（超出上限4.0bar）"
        nlp_result = nlp_extractor.extract_all(text)
        prescription = PrescriptionCheckContext.from_nlp_result(nlp_result, raw_text=text)

        violations = rules_engine.check_parameter_bounds(prescription)

        assert len(violations) > 0
        param_violations = [
            v for v in violations if v.violation_type == "parameter_bound"
        ]
        assert len(param_violations) > 0
        assert param_violations[0].parameter_name == "强度"

    def test_shockwave_intensity_normal(self, rules_engine, nlp_extractor):
        """冲击波强度正常 → 无违规"""
        text = "行体外冲击波治疗，强度2.5bar"
        nlp_result = nlp_extractor.extract_all(text)
        prescription = PrescriptionCheckContext.from_nlp_result(nlp_result, raw_text=text)

        violations = rules_engine.check_parameter_bounds(prescription)

        assert len(violations) == 0

    def test_ultrasound_time_over_max(self, rules_engine, nlp_extractor):
        """超声波时间超限 → 应检测到参数边界违规"""
        text = "行超声波治疗，强度2.0W/cm²，时间20分钟（超出上限15分钟）"
        nlp_result = nlp_extractor.extract_all(text)
        prescription = PrescriptionCheckContext.from_nlp_result(nlp_result, raw_text=text)

        violations = rules_engine.check_parameter_bounds(prescription)

        param_violations = [
            v for v in violations if v.violation_type == "parameter_bound"
        ]
        assert len(param_violations) > 0


class TestRulesEngineCrossPrescription:
    """跨处方互斥检测测试"""

    def test_shortwave_plus_microwave(self, rules_engine, nlp_extractor):
        """超短波 + 短波同时使用 → 应检测到跨处方违规"""
        prescriptions = [
            PrescriptionCheckContext.from_nlp_result(
                nlp_extractor.extract_all("患者左膝行超短波治疗，剂量80W")
            ),
            PrescriptionCheckContext.from_nlp_result(
                nlp_extractor.extract_all("同一患者右膝行短波治疗，剂量60W")
            ),
        ]

        violations = rules_engine.check_cross_prescription(prescriptions)

        assert len(violations) > 0
        cross_violations = [
            v for v in violations if v.violation_type == "cross_forbidden"
        ]
        assert len(cross_violations) > 0

    def test_independent_techniques_no_violation(self, rules_engine, nlp_extractor):
        """独立技术同时使用 → 无违规"""
        prescriptions = [
            PrescriptionCheckContext.from_nlp_result(
                nlp_extractor.extract_all("患者左膝行超短波治疗")
            ),
            PrescriptionCheckContext.from_nlp_result(
                nlp_extractor.extract_all("同一患者右手行蜡疗")
            ),
        ]

        violations = rules_engine.check_cross_prescription(prescriptions)

        cross_violations = [
            v for v in violations if v.violation_type == "cross_forbidden"
        ]
        assert len(cross_violations) == 0


class TestRulesEngineTimingWindows:
    """时间窗口检测测试"""

    def test_fracture_acute_timing_window(self, rules_engine, nlp_extractor):
        """骨折急性期时间窗口检测"""
        text = "患者左肱骨骨折急性期（伤后2周），行超声波治疗"
        nlp_result = nlp_extractor.extract_all(text)
        prescription = PrescriptionCheckContext.from_nlp_result(nlp_result, raw_text=text)

        violations = rules_engine.check_timing_windows(prescription)

        # 骨折急性期 (ci_001) 禁止超声波 (tech_007)
        timing_violations = [
            v for v in violations if v.violation_type == "timing_window"
        ]
        # 根据知识库，超声波与骨折急性期存在互斥
        assert len(timing_violations) > 0


class TestRulesEngineCheckAll:
    """综合检查测试"""

    def test_complete_check_high_risk(self, rules_engine, nlp_extractor):
        """高风险处方综合检查"""
        # 使用超出参数上限的强度（4.5bar > 4.0bar max）
        text = "患者左肱骨骨折急性期，行体外冲击波治疗，强度4.5bar，频率12Hz"
        nlp_result = nlp_extractor.extract_all(text)
        prescription = PrescriptionCheckContext.from_nlp_result(nlp_result, raw_text=text)

        violations = rules_engine.check_all(prescription)

        assert len(violations) > 0
        # 应该同时有互斥和参数超界违规
        violation_types = set(v.violation_type for v in violations)
        assert "forbidden_pair" in violation_types
        assert "parameter_bound" in violation_types

    def test_complete_check_normal(self, rules_engine, nlp_extractor):
        """正常处方综合检查"""
        text = "患者右膝关节僵硬恢复期，行超声波治疗，强度1.5W/cm²，时间10分钟"
        nlp_result = nlp_extractor.extract_all(text)
        prescription = PrescriptionCheckContext.from_nlp_result(nlp_result, raw_text=text)

        violations = rules_engine.check_all(prescription)

        # 正常处方应无违规
        # 允许的参数范围内应无任何违规
        assert len(violations) == 0


class TestRuleViolation:
    """RuleViolation 数据类测试"""

    def test_to_dict(self):
        """测试 to_dict 方法"""
        violation = RuleViolation(
            violation_type="forbidden_pair",
            technique_id="tech_001",
            technique_name="体外冲击波治疗",
            contraindication_id="ci_001",
            contraindication_name="骨折急性期",
            violated_rule="test rule",
            evidence="test evidence",
            severity="critical",
            message="Test message"
        )

        d = violation.to_dict()

        assert d["violation_type"] == "forbidden_pair"
        assert d["technique_id"] == "tech_001"
        assert d["technique_name"] == "体外冲击波治疗"
        assert d["contraindication_id"] == "ci_001"
        assert d["severity"] == "critical"


class TestViolationSummary:
    """违规摘要测试"""

    def test_get_violation_summary(self, rules_engine, nlp_extractor):
        """测试生成违规摘要"""
        text = "患者左肱骨骨折急性期，行体外冲击波治疗，强度4.5bar"
        nlp_result = nlp_extractor.extract_all(text)
        prescription = PrescriptionCheckContext.from_nlp_result(nlp_result, raw_text=text)

        violations = rules_engine.check_all(prescription)
        summary = rules_engine.get_violation_summary(violations)

        assert summary["total"] == len(violations)
        assert "by_type" in summary
        assert "by_severity" in summary
        assert "risk_score" in summary
        assert summary["risk_score"] > 0

    def test_empty_violations_summary(self, rules_engine):
        """空违规列表的摘要"""
        summary = rules_engine.get_violation_summary([])

        assert summary["total"] == 0
        assert summary["risk_score"] == 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])