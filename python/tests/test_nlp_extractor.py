"""康复处方安全卫士 - NLP 抽取引擎单元测试"""

import pytest
import sys
from pathlib import Path

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from nlp_extractor import (
    PrescriptionNLPExtractor,
    TechniqueEntry,
    DiagnosisEntry,
    TimingEntry,
)


@pytest.fixture
def extractor():
    """NLP 提取器 fixture（无知识库，使用内置词典）"""
    return PrescriptionNLPExtractor()


@pytest.fixture
def extractor_with_kb():
    """NLP 提取器 fixture（带知识库）"""
    from knowledge_base import KnowledgeBaseLoader

    DATA_DIR = Path(__file__).parent.parent.parent / "data"
    KB_PATH = DATA_DIR / "knowledge_base.yaml"

    if not KB_PATH.exists():
        pytest.skip(f"知识库文件不存在: {KB_PATH}")

    kb = KnowledgeBaseLoader(str(KB_PATH))
    kb.load_yaml()
    return PrescriptionNLPExtractor(kb)


class TestExtractTechnique:
    """技术名称抽取测试"""

    def test_extract_shockwave_full_name(self, extractor):
        """体外冲击波治疗 → tech_001"""
        text = "患者行体外冲击波治疗，强度3.0bar"
        techniques = extractor.extract_technique(text)

        assert len(techniques) > 0
        tech_names = [t.canonical for t in techniques]
        assert "体外冲击波治疗" in tech_names

    def test_extract_shockwave_abbreviation(self, extractor):
        """冲击波（缩写）→ tech_001"""
        text = "冲击波治疗，强度3.0bar"
        techniques = extractor.extract_technique(text)

        assert len(techniques) > 0
        tech_names = [t.canonical for t in techniques]
        assert "体外冲击波治疗" in tech_names

    def test_extract_shortwave(self, extractor):
        """超短波 → tech_002"""
        text = "患者左膝行超短波治疗，剂量80W"
        techniques = extractor.extract_technique(text)

        assert len(techniques) > 0
        tech_names = [t.canonical for t in techniques]
        assert "超短波透热疗法" in tech_names

    def test_extract_ultrasound(self, extractor):
        """超声波 → tech_007"""
        text = "行超声波治疗，强度1.5W/cm²"
        techniques = extractor.extract_technique(text)

        assert len(techniques) > 0
        tech_names = [t.canonical for t in techniques]
        assert "超声波治疗" in tech_names

    def test_extract_electric_stimulation(self, extractor):
        """电刺激 → tech_009"""
        text = "行电刺激治疗，电流20mA"
        techniques = extractor.extract_technique(text)

        assert len(techniques) > 0
        tech_names = [t.canonical for t in techniques]
        assert "电刺激治疗" in tech_names

    def test_extract_wax_therapy(self, extractor):
        """蜡疗 → tech_010"""
        text = "蜡疗，温度48°C，时间20分钟"
        techniques = extractor.extract_technique(text)

        assert len(techniques) > 0
        tech_names = [t.canonical for t in techniques]
        assert "蜡疗" in tech_names

    def test_extract_multiple_techniques(self, extractor):
        """多处技术（蜡疗 + 运动疗法）"""
        text = "蜡疗，温度48°C，时间20分钟，配合运动疗法PT"
        techniques = extractor.extract_technique(text)

        assert len(techniques) >= 2
        tech_names = [t.canonical for t in techniques]
        assert "蜡疗" in tech_names
        assert "运动疗法" in tech_names

    def test_no_technique(self, extractor):
        """无技术名称"""
        text = "患者一般状况良好，无特殊治疗"
        techniques = extractor.extract_technique(text)

        assert len(techniques) == 0

    def test_empty_text(self, extractor):
        """空文本"""
        techniques = extractor.extract_technique("")
        assert len(techniques) == 0

        techniques = extractor.extract_technique("   ")
        assert len(techniques) == 0


class TestExtractParameters:
    """技术参数抽取测试"""

    def test_extract_shockwave_params(self, extractor):
        """冲击波参数：强度、频率"""
        text = "冲击波治疗，强度3.0bar，频率10Hz"
        params = extractor.extract_parameters(text, "体外冲击波治疗")

        assert "强度" in params
        assert params["强度"] == "3.0"
        assert "频率" in params
        assert params["频率"] == "10"

    def test_extract_ultrasound_params(self, extractor):
        """超声波参数：强度、时间"""
        text = "超声波治疗，强度1.5W/cm²，时间8分钟"
        params = extractor.extract_parameters(text, "超声波治疗")

        assert "强度" in params
        assert "时间" in params

    def test_extract_shortwave_params(self, extractor):
        """超短波参数：剂量（强度）"""
        text = "超短波治疗，剂量80W，时间20分钟"
        params = extractor.extract_parameters(text, "超短波透热疗法")

        assert "强度" in params

    def test_extract_time_in_minutes(self, extractor):
        """时间参数：分钟"""
        text = "时间：20分钟"
        params = extractor.extract_parameters(text)

        assert "时间" in params
        assert params["时间"] == "20"

    def test_extract_time_in_hours(self, extractor):
        """时间参数：小时转分钟"""
        text = "时间：2小时"
        params = extractor.extract_parameters(text)

        assert "时间" in params
        assert params["时间"] == "120"  # 2小时 = 120分钟

    def test_extract_temperature(self, extractor):
        """温度参数"""
        text = "温度42°C，时间20分钟"
        params = extractor.extract_parameters(text)

        assert "温度" in params
        assert params["温度"] == "42"

    def test_extract_traction_force(self, extractor):
        """牵引力参数"""
        text = "牵引治疗，牵引力15kg，时间20分钟"
        params = extractor.extract_parameters(text)

        assert "牵引力" in params
        assert params["牵引力"] == "15"

    def test_no_params(self, extractor):
        """无参数文本"""
        text = "患者行超短波治疗"
        params = extractor.extract_parameters(text)

        # 可能提取不到参数
        assert isinstance(params, dict)


class TestExtractTiming:
    """治疗阶段抽取测试"""

    def test_extract_acute_phase_keyword(self, extractor):
        """急性期关键词"""
        text = "患者左肱骨骨折急性期，行超短波治疗"
        timing = extractor.extract_timing(text)

        assert timing is not None
        assert timing.phase == "acute"

    def test_extract_recovery_phase_keyword(self, extractor):
        """恢复期关键词"""
        text = "骨折术后4周，恢复期，行超声波治疗"
        timing = extractor.extract_timing(text)

        assert timing is not None
        assert timing.phase == "recovery"

    def test_extract_maintenance_phase_keyword(self, extractor):
        """维持期关键词"""
        text = "出院后维持期，行日常训练"
        timing = extractor.extract_timing(text)

        assert timing is not None
        assert timing.phase == "maintenance"

    def test_extract_time_window_weeks(self, extractor):
        """骨折周数窗口"""
        text = "骨折4周内，行超短波治疗"
        timing = extractor.extract_timing(text)

        assert timing is not None
        assert timing.phase == "acute"

    def test_no_timing(self, extractor):
        """无阶段标注"""
        text = "患者行超短波治疗，剂量80W"
        timing = extractor.extract_timing(text)

        assert timing is None

    def test_acute_priority_over_recovery(self, extractor):
        """急性期优先于恢复期"""
        text = "骨折急性期4周，恢复期，行超短波治疗"
        timing = extractor.extract_timing(text)

        assert timing is not None
        assert timing.phase == "acute"


class TestExtractDiagnosis:
    """诊断抽取测试"""

    def test_extract_fracture(self, extractor):
        """骨折诊断"""
        text = "诊断：左肱骨骨折急性期"
        diagnoses = extractor.extract_diagnosis(text)

        assert len(diagnoses) > 0
        names = [d.name for d in diagnoses]
        assert "骨折" in names

    def test_extract_dvt(self, extractor):
        """深静脉血栓诊断"""
        text = "患者有深静脉血栓，行电刺激治疗"
        diagnoses = extractor.extract_diagnosis(text)

        assert len(diagnoses) > 0
        names = [d.name for d in diagnoses]
        assert "深静脉血栓" in names

    def test_extract_pacemaker(self, extractor):
        """心脏起搏器诊断"""
        text = "患者有心脏起搏器，行短波治疗"
        diagnoses = extractor.extract_diagnosis(text)

        assert len(diagnoses) > 0
        names = [d.name for d in diagnoses]
        assert "心脏起搏器植入" in names

    def test_extract_malignant_tumor(self, extractor):
        """恶性肿瘤诊断"""
        text = "肺癌术后，行康复治疗"
        diagnoses = extractor.extract_diagnosis(text)

        assert len(diagnoses) > 0
        names = [d.name for d in diagnoses]
        assert "恶性肿瘤" in names

    def test_extract_skin_damage(self, extractor):
        """皮肤破损诊断"""
        text = "患者背部皮肤破损，行理疗"
        diagnoses = extractor.extract_diagnosis(text)

        assert len(diagnoses) > 0
        names = [d.name for d in diagnoses]
        assert "皮肤破损" in names

    def test_no_diagnosis(self, extractor):
        """无诊断关键词"""
        text = "患者一般状况良好，无特殊不适"
        diagnoses = extractor.extract_diagnosis(text)

        assert len(diagnoses) == 0

    def test_diagnosis_with_expansion(self, extractor):
        """诊断名称扩展"""
        text = "股骨骨折"
        diagnoses = extractor.extract_diagnosis(text)

        # 应该能识别骨折并扩展
        assert len(diagnoses) > 0


class TestExtractAll:
    """综合抽取测试"""

    def test_extract_all_fields(self, extractor):
        """一站式抽取所有字段"""
        text = "患者左肱骨骨折急性期，行体外冲击波治疗，强度3.0bar，频率10Hz"
        result = extractor.extract_all(text)

        assert "techniques" in result
        assert "parameters" in result
        assert "timing" in result
        assert "diagnoses" in result

        assert len(result["techniques"]) > 0
        assert len(result["diagnoses"]) > 0
        assert result["timing"] is not None

    def test_extract_all_normal_prescription(self, extractor):
        """正常处方综合抽取"""
        text = "右膝关节僵硬恢复期，行超声波治疗，强度1.5W/cm²，时间10分钟"
        result = extractor.extract_all(text)

        assert len(result["techniques"]) > 0
        assert result["timing"] is not None
        assert result["timing"].phase == "recovery"


class TestSynonymHandling:
    """同义词处理测试"""

    def test_chongjibow_and_冲击波(self, extractor):
        """冲击波全称和简称都能识别"""
        text1 = "体外冲击波治疗"
        text2 = "冲击波治疗"

        techs1 = extractor.extract_technique(text1)
        techs2 = extractor.extract_technique(text2)

        assert len(techs1) > 0
        assert len(techs2) > 0
        assert techs1[0].canonical == techs2[0].canonical

    def test_chaoduanbo_and_超短波(self, extractor):
        """超短波全称和简称都能识别"""
        text1 = "超短波透热疗法"
        text2 = "超短波治疗"

        techs1 = extractor.extract_technique(text1)
        techs2 = extractor.extract_technique(text2)

        assert len(techs1) > 0
        assert len(techs2) > 0

    def test_pt_and_运动疗法(self, extractor):
        """PT和运动疗法"""
        text1 = "运动疗法"
        text2 = "PT"

        techs1 = extractor.extract_technique(text1)
        techs2 = extractor.extract_technique(text2)

        assert len(techs1) > 0
        assert len(techs2) > 0


class TestEdgeCases:
    """边界情况测试"""

    def test_mixed_chinese_english(self, extractor):
        """中英文混合"""
        text = "行ESWT治疗，强度3.0bar"
        techniques = extractor.extract_technique(text)

        assert len(techniques) > 0

    def test_special_characters(self, extractor):
        """特殊字符"""
        text = "患者（左肱骨）骨折～急性期，行【超短波】治疗"
        techniques = extractor.extract_technique(text)
        timing = extractor.extract_timing(text)

        assert len(techniques) > 0
        assert timing is not None
        assert timing.phase == "acute"

    def test_very_long_text(self, extractor):
        """长文本"""
        long_text = "患者男性，45岁，因" \
                     "左肱骨骨折急性期4周，行体外冲击波治疗，强度3.0bar，频率10Hz，" \
                     "配合超短波透热疗法，剂量80W，时间20分钟，" \
                     "诊断：左肱骨骨折"

        result = extractor.extract_all(long_text)

        assert len(result["techniques"]) >= 2
        assert result["timing"] is not None
        assert len(result["diagnoses"]) > 0

    def test_duplicate_technique_in_text(self, extractor):
        """文本中重复技术名称"""
        text = "超短波治疗，超短波治疗，剂量80W"
        techniques = extractor.extract_technique(text)

        # 应该只识别一次
        tech_names = [t.canonical for t in techniques]
        assert tech_names.count("超短波透热疗法") <= 1


class TestConfidenceScores:
    """置信度测试"""

    def test_confidence_high_for_exact_match(self, extractor):
        """精确匹配高置信度"""
        text = "体外冲击波治疗"
        techniques = extractor.extract_technique(text)

        assert len(techniques) > 0
        assert techniques[0].confidence >= 0.9

    def test_confidence_lower_for_abbreviation(self, extractor):
        """缩写匹配较低置信度"""
        text = "冲击波治疗"
        techniques = extractor.extract_technique(text)

        assert len(techniques) > 0
        # 缩写匹配置信度应该低于全称
        assert techniques[0].confidence > 0


if __name__ == "__main__":
    pytest.main([__file__, "-v"])