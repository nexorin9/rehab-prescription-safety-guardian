"""康复处方安全卫士 - 处方数据模型

定义康复处方的核心数据结构：
- TechniqueEntry: 技术条目（名称、参数、治疗阶段）
- Prescription: 处方数据类（患者、诊断、日期、技术列表）

支持从字典序列化/反序列化，用于 JSON/CSV 格式的处方数据交换。

Usage:
    prescription = Prescription.from_dict(data)
    data = prescription.to_dict()
    text = prescription.get_text_representation()
    prescription.validate()
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any

try:
    from .nlp_extractor import TechniqueEntry
except ImportError:
    from nlp_extractor import TechniqueEntry

logger = logging.getLogger(__name__)


@dataclass
class PrescriptionTechniqueEntry:
    """处方技术条目（简化版，用于 Prescription 数据模型）

    Attributes:
        name: 技术名称（标准名称）
        parameters: 技术参数字典 {参数名: 值}
        timing: 治疗阶段（acute/recovery/maintenance）
    """
    name: str
    parameters: Dict[str, str] = field(default_factory=dict)
    timing: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "name": self.name,
            "parameters": self.parameters,
            "timing": self.timing,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "PrescriptionTechniqueEntry":
        """从字典创建技术条目

        Args:
            data: 字典格式的技术条目数据

        Returns:
            PrescriptionTechniqueEntry 实例
        """
        return cls(
            name=data.get("name", ""),
            parameters=data.get("parameters", {}),
            timing=data.get("timing"),
        )

    def to_technique_entry(self) -> TechniqueEntry:
        """转换为 NLP 引擎的 TechniqueEntry"""
        return TechniqueEntry(
            canonical=self.name,
            technique_id="",  # ID 由 NLP 引擎或知识库填充
            original_text=self.name,
            parameters=self.parameters,
            timing=self.timing,
            confidence=1.0,
        )

    @classmethod
    def from_technique_entry(cls, entry: TechniqueEntry) -> "PrescriptionTechniqueEntry":
        """从 NLP 引擎的 TechniqueEntry 创建"""
        return cls(
            name=entry.canonical,
            parameters=entry.parameters,
            timing=entry.timing,
        )


@dataclass
class Prescription:
    """康复处方数据模型

    Attributes:
        patient_id: 患者ID
        diagnosis: 诊断描述
        prescription_date: 处方日期（YYYY-MM-DD 格式）
        techniques: 技术条目列表
    """

    patient_id: str
    diagnosis: str
    prescription_date: str
    techniques: List[PrescriptionTechniqueEntry] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式（用于 JSON 序列化）"""
        return {
            "patient_id": self.patient_id,
            "diagnosis": self.diagnosis,
            "prescription_date": self.prescription_date,
            "techniques": [t.to_dict() for t in self.techniques],
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Prescription":
        """从字典创建处方对象

        Args:
            data: 字典格式的处方数据

        Returns:
            Prescription 实例
        """
        techniques = [
            PrescriptionTechniqueEntry.from_dict(t)
            for t in data.get("techniques", [])
        ]

        return cls(
            patient_id=data.get("patient_id", ""),
            diagnosis=data.get("diagnosis", ""),
            prescription_date=data.get("prescription_date", ""),
            techniques=techniques,
        )

    def get_text_representation(self) -> str:
        """生成可读文本表示（用于调试和日志）

        Returns:
            可读的多行文本
        """
        lines = [
            f"患者ID: {self.patient_id}",
            f"诊断: {self.diagnosis}",
            f"处方日期: {self.prescription_date}",
            "技术列表:",
        ]

        for i, tech in enumerate(self.techniques, 1):
            lines.append(f"  {i}. {tech.name}")
            if tech.timing:
                timing_map = {
                    "acute": "急性期",
                    "recovery": "恢复期",
                    "maintenance": "维持期",
                }
                lines.append(f"     阶段: {timing_map.get(tech.timing, tech.timing)}")
            if tech.parameters:
                params_str = ", ".join(
                    f"{k}={v}" for k, v in tech.parameters.items()
                )
                lines.append(f"     参数: {params_str}")

        return "\n".join(lines)

    def validate(self) -> List[str]:
        """校验必填字段

        Returns:
            错误信息列表；若为空则表示校验通过
        """
        errors = []

        if not self.patient_id or not self.patient_id.strip():
            errors.append("患者ID不能为空")

        if not self.diagnosis or not self.diagnosis.strip():
            errors.append("诊断不能为空")

        if not self.prescription_date or not self.prescription_date.strip():
            errors.append("处方日期不能为空")

        if not self.techniques:
            errors.append("技术列表不能为空（至少需要一个康复技术）")

        # 检查每个技术条目的有效性
        for i, tech in enumerate(self.techniques, 1):
            if not tech.name or not tech.name.strip():
                errors.append(f"第{i}个技术名称不能为空")

            # 校验参数值格式（数字）
            for param_name, param_value in tech.parameters.items():
                try:
                    float(param_value)
                except ValueError:
                    errors.append(
                        f"第{i}个技术参数[{param_name}]值'{param_value}'不是有效数字"
                    )

        return errors

    def add_technique(
        self,
        name: str,
        parameters: Optional[Dict[str, str]] = None,
        timing: Optional[str] = None,
    ) -> None:
        """添加技术条目

        Args:
            name: 技术名称
            parameters: 技术参数
            timing: 治疗阶段
        """
        self.techniques.append(
            PrescriptionTechniqueEntry(
                name=name,
                parameters=parameters or {},
                timing=timing,
            )
        )

    def get_technique_names(self) -> List[str]:
        """获取所有技术名称列表"""
        return [t.name for t in self.techniques]

    def get_all_parameters(self) -> Dict[str, str]:
        """获取所有技术的参数字典（合并）"""
        all_params: Dict[str, str] = {}
        for tech in self.techniques:
            all_params.update(tech.parameters)
        return all_params


# 便捷函数
def load_prescription_from_dict(data: Dict[str, Any]) -> Prescription:
    """从字典加载处方（便捷函数）"""
    return Prescription.from_dict(data)


def prescription_to_dict(prescription: Prescription) -> Dict[str, Any]:
    """将处方转换为字典（便捷函数）"""
    return prescription.to_dict()


if __name__ == "__main__":
    # 简单测试
    logging.basicConfig(level=logging.INFO)

    # 测试数据
    test_data = {
        "patient_id": "P20240426001",
        "diagnosis": "左肱骨骨折急性期",
        "prescription_date": "2026-04-26",
        "techniques": [
            {
                "name": "超短波透热疗法",
                "parameters": {"强度": "80", "时间": "20"},
                "timing": "acute",
            },
            {
                "name": "体外冲击波治疗",
                "parameters": {"强度": "3.5", "频率": "12"},
                "timing": "acute",
            },
        ],
    }

    print("=" * 60)
    print("处方数据模型测试")
    print("=" * 60)

    # 测试 from_dict
    prescription = Prescription.from_dict(test_data)
    print("\n【原始数据 -> 对象】")
    print(prescription.get_text_representation())

    # 测试 to_dict
    print("\n【对象 -> 字典】")
    result_dict = prescription.to_dict()
    import json
    print(json.dumps(result_dict, ensure_ascii=False, indent=2))

    # 测试 validate
    print("\n【校验测试】")
    errors = prescription.validate()
    if errors:
        print(f"校验失败: {errors}")
    else:
        print("校验通过")

    # 测试空技术列表校验
    print("\n【空技术列表校验测试】")
    empty_prescription = Prescription(
        patient_id="P001",
        diagnosis="测试",
        prescription_date="2026-04-26",
        techniques=[],
    )
    errors = empty_prescription.validate()
    print(f"校验结果: {errors}")

    # 测试添加技术
    print("\n【添加技术测试】")
    prescription.add_technique(
        name="超声波治疗",
        parameters={"强度": "1.5", "时间": "10"},
        timing="recovery",
    )
    print(prescription.get_text_representation())
