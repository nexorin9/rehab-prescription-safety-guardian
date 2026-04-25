"""康复处方安全卫士 - 处方数据模型单元测试

测试 Prescription 和 PrescriptionTechniqueEntry 数据类的：
- 序列化/反序列化（from_dict/to_dict）
- 文本表示（get_text_representation）
- 字段校验（validate）
- 技术添加（add_technique）
"""

import pytest
import sys
from pathlib import Path

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from prescription import (
    Prescription,
    PrescriptionTechniqueEntry,
    load_prescription_from_dict,
    prescription_to_dict,
)


class TestPrescriptionTechniqueEntry:
    """PrescriptionTechniqueEntry 单元测试"""

    def test_to_dict(self):
        """测试字典转换"""
        entry = PrescriptionTechniqueEntry(
            name="超短波透热疗法",
            parameters={"强度": "80", "时间": "20"},
            timing="acute",
        )
        result = entry.to_dict()

        assert result["name"] == "超短波透热疗法"
        assert result["parameters"] == {"强度": "80", "时间": "20"}
        assert result["timing"] == "acute"

    def test_from_dict(self):
        """测试从字典创建"""
        data = {
            "name": "体外冲击波治疗",
            "parameters": {"强度": "3.5", "频率": "12"},
            "timing": "recovery",
        }
        entry = PrescriptionTechniqueEntry.from_dict(data)

        assert entry.name == "体外冲击波治疗"
        assert entry.parameters == {"强度": "3.5", "频率": "12"}
        assert entry.timing == "recovery"

    def test_from_dict_with_defaults(self):
        """测试从字典创建（使用默认值）"""
        data = {"name": "超声波治疗"}
        entry = PrescriptionTechniqueEntry.from_dict(data)

        assert entry.name == "超声波治疗"
        assert entry.parameters == {}
        assert entry.timing is None

    def test_to_technique_entry(self):
        """测试转换为 NLP 引擎的 TechniqueEntry"""
        entry = PrescriptionTechniqueEntry(
            name="超短波透热疗法",
            parameters={"强度": "80"},
            timing="acute",
        )
        te = entry.to_technique_entry()

        assert te.canonical == "超短波透热疗法"
        assert te.parameters == {"强度": "80"}
        assert te.timing == "acute"
        assert te.technique_id == ""  # ID 应为空
        assert te.confidence == 1.0

    def test_from_technique_entry(self):
        """测试从 TechniqueEntry 创建"""
        from nlp_extractor import TechniqueEntry

        original = TechniqueEntry(
            canonical="短波透热疗法",
            technique_id="tech_003",
            original_text="短波",
            parameters={"剂量": "60"},
            timing="recovery",
            confidence=0.9,
        )
        entry = PrescriptionTechniqueEntry.from_technique_entry(original)

        assert entry.name == "短波透热疗法"
        assert entry.parameters == {"剂量": "60"}
        assert entry.timing == "recovery"


class TestPrescription:
    """Prescription 单元测试"""

    def test_to_dict(self):
        """测试字典转换"""
        prescription = Prescription(
            patient_id="P20240426001",
            diagnosis="左肱骨骨折急性期",
            prescription_date="2026-04-26",
            techniques=[
                PrescriptionTechniqueEntry(
                    name="超短波透热疗法",
                    parameters={"强度": "80", "时间": "20"},
                    timing="acute",
                ),
            ],
        )

        result = prescription.to_dict()

        assert result["patient_id"] == "P20240426001"
        assert result["diagnosis"] == "左肱骨骨折急性期"
        assert result["prescription_date"] == "2026-04-26"
        assert len(result["techniques"]) == 1
        assert result["techniques"][0]["name"] == "超短波透热疗法"

    def test_from_dict(self):
        """测试从字典创建"""
        data = {
            "patient_id": "P001",
            "diagnosis": "右膝关节僵硬",
            "prescription_date": "2026-04-25",
            "techniques": [
                {
                    "name": "超声波治疗",
                    "parameters": {"强度": "1.5"},
                    "timing": "recovery",
                },
                {
                    "name": "蜡疗",
                    "parameters": {"温度": "48", "时间": "20"},
                    "timing": None,
                },
            ],
        }

        prescription = Prescription.from_dict(data)

        assert prescription.patient_id == "P001"
        assert prescription.diagnosis == "右膝关节僵硬"
        assert prescription.prescription_date == "2026-04-25"
        assert len(prescription.techniques) == 2
        assert prescription.techniques[0].name == "超声波治疗"
        assert prescription.techniques[1].name == "蜡疗"

    def test_from_dict_with_empty_techniques(self):
        """测试从字典创建（空技术列表）"""
        data = {
            "patient_id": "P001",
            "diagnosis": "测试诊断",
            "prescription_date": "2026-04-26",
            "techniques": [],
        }

        prescription = Prescription.from_dict(data)

        assert prescription.patient_id == "P001"
        assert len(prescription.techniques) == 0

    def test_get_text_representation(self):
        """测试文本表示"""
        prescription = Prescription(
            patient_id="P001",
            diagnosis="左肩周炎",
            prescription_date="2026-04-26",
            techniques=[
                PrescriptionTechniqueEntry(
                    name="超短波透热疗法",
                    parameters={"强度": "80", "时间": "20"},
                    timing="acute",
                ),
                PrescriptionTechniqueEntry(
                    name="红外线治疗",
                    parameters={"时间": "15"},
                    timing=None,
                ),
            ],
        )

        text = prescription.get_text_representation()

        assert "P001" in text
        assert "左肩周炎" in text
        assert "2026-04-26" in text
        assert "超短波透热疗法" in text
        assert "红外线治疗" in text
        assert "急性期" in text

    def test_validate_valid(self):
        """测试校验（有效数据）"""
        prescription = Prescription(
            patient_id="P001",
            diagnosis="测试诊断",
            prescription_date="2026-04-26",
            techniques=[
                PrescriptionTechniqueEntry(name="超声波治疗"),
            ],
        )

        errors = prescription.validate()

        assert len(errors) == 0

    def test_validate_empty_patient_id(self):
        """测试校验（空患者ID）"""
        prescription = Prescription(
            patient_id="",
            diagnosis="测试诊断",
            prescription_date="2026-04-26",
            techniques=[
                PrescriptionTechniqueEntry(name="超声波治疗"),
            ],
        )

        errors = prescription.validate()

        assert "患者ID不能为空" in errors

    def test_validate_empty_diagnosis(self):
        """测试校验（空诊断）"""
        prescription = Prescription(
            patient_id="P001",
            diagnosis="",
            prescription_date="2026-04-26",
            techniques=[
                PrescriptionTechniqueEntry(name="超声波治疗"),
            ],
        )

        errors = prescription.validate()

        assert "诊断不能为空" in errors

    def test_validate_empty_date(self):
        """测试校验（空日期）"""
        prescription = Prescription(
            patient_id="P001",
            diagnosis="测试诊断",
            prescription_date="",
            techniques=[
                PrescriptionTechniqueEntry(name="超声波治疗"),
            ],
        )

        errors = prescription.validate()

        assert "处方日期不能为空" in errors

    def test_validate_empty_techniques(self):
        """测试校验（空技术列表）"""
        prescription = Prescription(
            patient_id="P001",
            diagnosis="测试诊断",
            prescription_date="2026-04-26",
            techniques=[],
        )

        errors = prescription.validate()

        assert "技术列表不能为空（至少需要一个康复技术）" in errors

    def test_validate_invalid_parameter(self):
        """测试校验（无效参数值）"""
        prescription = Prescription(
            patient_id="P001",
            diagnosis="测试诊断",
            prescription_date="2026-04-26",
            techniques=[
                PrescriptionTechniqueEntry(
                    name="超声波治疗",
                    parameters={"强度": "invalid"},  # 非数字
                ),
            ],
        )

        errors = prescription.validate()

        assert any("不是有效数字" in e for e in errors)

    def test_add_technique(self):
        """测试添加技术"""
        prescription = Prescription(
            patient_id="P001",
            diagnosis="测试诊断",
            prescription_date="2026-04-26",
            techniques=[],
        )

        assert len(prescription.techniques) == 0

        prescription.add_technique(
            name="超短波透热疗法",
            parameters={"强度": "80"},
            timing="acute",
        )

        assert len(prescription.techniques) == 1
        assert prescription.techniques[0].name == "超短波透热疗法"
        assert prescription.techniques[0].timing == "acute"

        prescription.add_technique(
            name="蜡疗",
            parameters={"温度": "48"},
        )

        assert len(prescription.techniques) == 2
        assert prescription.techniques[1].name == "蜡疗"
        assert prescription.techniques[1].timing is None

    def test_get_technique_names(self):
        """测试获取技术名称列表"""
        prescription = Prescription(
            patient_id="P001",
            diagnosis="测试诊断",
            prescription_date="2026-04-26",
            techniques=[
                PrescriptionTechniqueEntry(name="超短波透热疗法"),
                PrescriptionTechniqueEntry(name="体外冲击波治疗"),
                PrescriptionTechniqueEntry(name="超声波治疗"),
            ],
        )

        names = prescription.get_technique_names()

        assert names == [
            "超短波透热疗法",
            "体外冲击波治疗",
            "超声波治疗",
        ]

    def test_get_all_parameters(self):
        """测试获取所有参数字典"""
        prescription = Prescription(
            patient_id="P001",
            diagnosis="测试诊断",
            prescription_date="2026-04-26",
            techniques=[
                PrescriptionTechniqueEntry(
                    name="超短波透热疗法",
                    parameters={"强度": "80", "时间": "20"},
                ),
                PrescriptionTechniqueEntry(
                    name="体外冲击波治疗",
                    parameters={"强度": "3.5", "频率": "12"},
                ),
            ],
        )

        all_params = prescription.get_all_parameters()

        assert "强度" in all_params
        assert "时间" in all_params
        assert "频率" in all_params
        assert all_params["强度"] == "3.5"  # 后面的覆盖前面的


class TestConvenienceFunctions:
    """便捷函数单元测试"""

    def test_load_prescription_from_dict(self):
        """测试从字典加载处方"""
        data = {
            "patient_id": "P001",
            "diagnosis": "测试",
            "prescription_date": "2026-04-26",
            "techniques": [
                {"name": "超声波治疗"},
            ],
        }

        prescription = load_prescription_from_dict(data)

        assert prescription.patient_id == "P001"
        assert len(prescription.techniques) == 1

    def test_prescription_to_dict(self):
        """测试将处方转换为字典"""
        prescription = Prescription(
            patient_id="P001",
            diagnosis="测试",
            prescription_date="2026-04-26",
            techniques=[
                PrescriptionTechniqueEntry(name="超声波治疗"),
            ],
        )

        result = prescription_to_dict(prescription)

        assert result["patient_id"] == "P001"
        assert "techniques" in result


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
