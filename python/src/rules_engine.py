"""康复处方安全卫士 - 互斥规则匹配引擎

实现康复处方安全检查的核心规则匹配逻辑：
- 单处方内部互斥检测（技术×禁忌证）
- 跨处方互斥检测（技术组合互斥）
- 参数边界检测（强度/频次等超界检查）
- 时间窗口检测（急性期时间窗口违规）

Usage:
    engine = RulesEngine(kb_loader)
    violations = engine.check_single_prescription(prescription, kb_loader)
    violations = engine.check_cross_prescription(prescriptions, kb_loader)
    violations = engine.check_parameter_bounds(prescription, kb_loader)
    violations = engine.check_timing_windows(prescription, kb_loader)
"""

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Any, Tuple

try:
    from .knowledge_base import (
        KnowledgeBaseLoader, ForbiddenPair, CrossForbiddenPair,
        TechniqueParameterBounds, ParameterBound, TimingWindow
    )
    from .nlp_extractor import TechniqueEntry, DiagnosisEntry, TimingEntry
except ImportError:
    from knowledge_base import (
        KnowledgeBaseLoader, ForbiddenPair, CrossForbiddenPair,
        TechniqueParameterBounds, ParameterBound, TimingWindow
    )
    from nlp_extractor import TechniqueEntry, DiagnosisEntry, TimingEntry

logger = logging.getLogger(__name__)


@dataclass
class RuleViolation:
    """规则违规记录

    Attributes:
        violation_type: 违规类型（forbidden_pair/cross_forbidden/parameter_bound/timing_window）
        technique_id: 触发违规的技术ID
        technique_name: 触发违规的技术名称
        contraindication_id: 关联的禁忌证ID（互斥违规时）
        contraindication_name: 关联的禁忌证名称
        parameter_name: 违规的参数名称（参数边界违规时）
        parameter_value: 实际参数值
        parameter_bound: 参数边界值
        violated_rule: 触发的规则描述
        evidence: 证据文本（原文中触发匹配的片段）
        severity: 严重程度（critical/high/medium/low）
        message: 人类可读的风险说明
    """
    violation_type: str
    technique_id: str
    technique_name: str
    contraindication_id: Optional[str] = None
    contraindication_name: Optional[str] = None
    parameter_name: Optional[str] = None
    parameter_value: Optional[str] = None
    parameter_bound: Optional[str] = None
    violated_rule: str = ""
    evidence: str = ""
    severity: str = "high"
    message: str = ""

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "violation_type": self.violation_type,
            "technique_id": self.technique_id,
            "technique_name": self.technique_name,
            "contraindication_id": self.contraindication_id,
            "contraindication_name": self.contraindication_name,
            "parameter_name": self.parameter_name,
            "parameter_value": self.parameter_value,
            "parameter_bound": self.parameter_bound,
            "violated_rule": self.violated_rule,
            "evidence": self.evidence,
            "severity": self.severity,
            "message": self.message,
        }


@dataclass
class PrescriptionCheckContext:
    """处方检查上下文

    封装处方检查所需的所有信息，作为各检查方法的统一输入格式。
    该类与 NLP 抽取引擎的输出格式兼容。
    """
    patient_id: str = ""
    diagnosis_text: str = ""
    prescription_date: Optional[str] = None
    techniques: List[TechniqueEntry] = field(default_factory=list)
    diagnoses: List[DiagnosisEntry] = field(default_factory=list)
    timing: Optional[TimingEntry] = None
    raw_text: str = ""
    # 全局参数字典（从 NLP 提取结果的 parameters 字段获取）
    parameters: Dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_nlp_result(cls, nlp_result: Dict[str, Any],
                        patient_id: str = "",
                        prescription_date: Optional[str] = None,
                        raw_text: str = "") -> "PrescriptionCheckContext":
        """从NLP提取结果创建检查上下文

        Args:
            nlp_result: NLP抽取引擎的输出
            patient_id: 患者ID
            prescription_date: 处方日期
            raw_text: 原始文本

        Returns:
            检查上下文实例
        """
        return cls(
            patient_id=patient_id,
            diagnosis_text="",
            prescription_date=prescription_date,
            techniques=nlp_result.get("techniques", []),
            diagnoses=nlp_result.get("diagnoses", []),
            timing=nlp_result.get("timing"),
            raw_text=raw_text,
            parameters=nlp_result.get("parameters", {})
        )


class RulesEngine:
    """互斥规则匹配引擎

    执行康复处方安全规则检查，包括：
    - 单处方内部互斥（技术×禁忌证）
    - 跨处方互斥（禁止的技术组合）
    - 参数边界检查
    - 时间窗口检查
    """

    # 严重程度数值映射（用于评分计算）
    SEVERITY_SCORES = {
        "critical": 10,
        "high": 7,
        "medium": 4,
        "low": 1,
    }

    def __init__(self, kb_loader: Optional[KnowledgeBaseLoader] = None):
        """初始化规则引擎

        Args:
            kb_loader: 知识库加载器实例
        """
        self._kb = kb_loader

    def set_kb(self, kb_loader: KnowledgeBaseLoader) -> None:
        """设置知识库加载器

        Args:
            kb_loader: 知识库加载器实例
        """
        self._kb = kb_loader

    def check_single_prescription(
        self,
        prescription: PrescriptionCheckContext,
        kb: Optional[KnowledgeBaseLoader] = None
    ) -> List[RuleViolation]:
        """检测单处方内部互斥（技术×禁忌证）

        检查处方中的技术是否与患者禁忌证冲突。

        Args:
            prescription: 处方检查上下文
            kb: 知识库加载器（若为None则使用实例配置）

        Returns:
            违规记录列表
        """
        violations = []
        kb = kb or self._kb

        if kb is None:
            logger.warning("知识库未配置，跳过单处方互斥检查")
            return violations

        # 获取患者禁忌证ID列表
        patient_ci_ids = self._get_patient_contraindication_ids(prescription)

        # 检查每个技术的禁忌证
        for tech in prescription.techniques:
            tech_id = tech.technique_id

            # 获取该技术的互斥规则
            forbidden_pairs = kb.get_forbidden_pairs(tech_id)

            for fp in forbidden_pairs:
                # 检查患者是否有该技术禁止的禁忌证
                for ci_id in patient_ci_ids:
                    if ci_id in fp.contraindication_ids:
                        # 找到匹配的禁忌证详情
                        ci = kb.get_contraindication(ci_id)
                        ci_name = ci.name if ci else ci_id

                        violation = RuleViolation(
                            violation_type="forbidden_pair",
                            technique_id=tech_id,
                            technique_name=tech.canonical,
                            contraindication_id=ci_id,
                            contraindication_name=ci_name,
                            violated_rule=f"{tech.canonical} 禁用于 {ci_name}",
                            evidence=tech.original_text,
                            severity=fp.severity,
                            message=f"【{fp.severity.upper()}】{tech.canonical} 禁用于 {ci_name}。{fp.reason}"
                        )
                        violations.append(violation)
                        logger.debug(f"单处方互斥: {tech.canonical} vs {ci_name}")

        return violations

    def check_cross_prescription(
        self,
        prescriptions: List[PrescriptionCheckContext],
        kb: Optional[KnowledgeBaseLoader] = None
    ) -> List[RuleViolation]:
        """检测跨处方互斥（技术组合互斥）

        检查多个处方中是否存在禁止同时使用的技术组合。

        Args:
            prescriptions: 处方列表
            kb: 知识库加载器

        Returns:
            违规记录列表
        """
        violations = []
        kb = kb or self._kb

        if kb is None:
            logger.warning("知识库未配置，跳过跨处方互斥检查")
            return violations

        # 获取所有技术的technique_id集合
        all_tech_ids: Set[str] = set()
        tech_map: Dict[str, TechniqueEntry] = {}  # tech_id -> technique entry

        for p in prescriptions:
            for tech in p.techniques:
                all_tech_ids.add(tech.technique_id)
                tech_map[tech.technique_id] = tech

        # 获取跨技术互斥规则
        cross_rules = kb.get_cross_forbidden_pairs()

        for rule in cross_rules:
            rule_tech_ids = set(rule.techniques)

            # 检查是否存在禁止组合
            if rule_tech_ids.issubset(all_tech_ids):
                # 找到了禁止组合
                tech_names = []
                tech_originals = []
                for tid in rule.techniques:
                    if tid in tech_map:
                        tech_names.append(tech_map[tid].canonical)
                        tech_originals.append(tech_map[tid].original_text)

                violation = RuleViolation(
                    violation_type="cross_forbidden",
                    technique_id=",".join(rule.techniques),
                    technique_name=" + ".join(tech_names),
                    violated_rule=f"禁止组合: {' + '.join(tech_names)}",
                    evidence="; ".join(tech_originals),
                    severity=rule.severity,
                    message=f"【{rule.severity.upper()}】{' + '.join(tech_names)} 禁止同时使用。{rule.reason}（{rule.condition}）"
                )
                violations.append(violation)
                logger.debug(f"跨处方互斥: {violation.technique_name}")

        return violations

    def check_parameter_bounds(
        self,
        prescription: PrescriptionCheckContext,
        kb: Optional[KnowledgeBaseLoader] = None
    ) -> List[RuleViolation]:
        """检测参数超界

        检查技术参数是否超出知识库定义的边界值。

        Args:
            prescription: 处方检查上下文
            kb: 知识库加载器

        Returns:
            违规记录列表
        """
        violations = []
        kb = kb or self._kb

        if kb is None:
            logger.warning("知识库未配置，跳过参数边界检查")
            return violations

        # 使用全局参数字典（来自 NLP 提取结果）
        global_params = prescription.parameters

        for tech in prescription.techniques:
            tech_id = tech.technique_id
            bounds = kb.get_parameter_bounds(tech_id)

            if bounds is None:
                continue

            # 获取该技术的参数边界
            for bound_param in bounds.parameters:
                param_name = bound_param.name

                # 从全局参数字典中查找对应值
                param_value_str = global_params.get(param_name)

                if not param_value_str:
                    continue

                # 解析参数值
                try:
                    param_value = float(param_value_str)
                except ValueError:
                    logger.warning(f"无法解析参数值: {param_value_str}")
                    continue

                # 检查是否超界
                if param_value > bound_param.max:
                    violation = RuleViolation(
                        violation_type="parameter_bound",
                        technique_id=tech_id,
                        technique_name=tech.canonical,
                        parameter_name=param_name,
                        parameter_value=param_value_str,
                        parameter_bound=f"最大{bound_param.max}{bound_param.unit}",
                        violated_rule=f"{tech.canonical} {param_name}不得超过 {bound_param.max}{bound_param.unit}",
                        evidence=f"{param_name}={param_value_str}{bound_param.unit}",
                        severity=self._get_parameter_violation_severity(param_value, bound_param),
                        message=f"【参数超界】{tech.canonical} {param_name}={param_value_str}{bound_param.unit}，超过安全上限 {bound_param.max}{bound_param.unit}。{bound_param.description}"
                    )
                    violations.append(violation)
                    logger.debug(f"参数超界: {tech.canonical} {param_name}={param_value_str}")

                elif param_value < bound_param.min:
                    violation = RuleViolation(
                        violation_type="parameter_bound",
                        technique_id=tech_id,
                        technique_name=tech.canonical,
                        parameter_name=param_name,
                        parameter_value=param_value_str,
                        parameter_bound=f"最小{bound_param.min}{bound_param.unit}",
                        violated_rule=f"{tech.canonical} {param_name}不得低于 {bound_param.min}{bound_param.unit}",
                        evidence=f"{param_name}={param_value_str}{bound_param.unit}",
                        severity="medium",
                        message=f"【参数偏低】{tech.canonical} {param_name}={param_value_str}{bound_param.unit}，低于安全下限 {bound_param.min}{bound_param.unit}。{bound_param.description}"
                    )
                    violations.append(violation)

        return violations

    def check_timing_windows(
        self,
        prescription: PrescriptionCheckContext,
        kb: Optional[KnowledgeBaseLoader] = None
    ) -> List[RuleViolation]:
        """检测时间窗口违规

        检查是否存在时间窗口冲突（如骨折急性期开具特定技术）。

        Args:
            prescription: 处方检查上下文
            kb: 知识库加载器

        Returns:
            违规记录列表
        """
        violations = []
        kb = kb or self._kb

        if kb is None:
            logger.warning("知识库未配置，跳过时间窗口检查")
            return violations

        # 获取患者的时间相关禁忌证
        patient_ci_ids = self._get_patient_contraindication_ids(prescription)

        for ci_id in patient_ci_ids:
            timing_window = kb.get_timing_window(ci_id)
            if timing_window is None:
                continue

            ci = kb.get_contraindication(ci_id)
            ci_name = ci.name if ci else ci_id

            # 获取该禁忌证禁止的技术
            forbidden_pairs = kb.get_contraindication_forbidden_pairs(ci_id)

            for fp in forbidden_pairs:
                tech_id = fp.technique_id
                # 检查处方中是否有该技术
                for tech in prescription.techniques:
                    if tech.technique_id == tech_id:
                        # 技术存在于该禁忌证的时间窗口内
                        window_desc = self._format_timing_window(timing_window)
                        violation = RuleViolation(
                            violation_type="timing_window",
                            technique_id=tech_id,
                            technique_name=tech.canonical,
                            contraindication_id=ci_id,
                            contraindication_name=ci_name,
                            violated_rule=f"{tech.canonical} 在{ci_name}期间（{window_desc}）禁止使用",
                            evidence=tech.original_text,
                            severity=timing_window.severity,
                            message=f"【时间窗口】{ci_name}期间（{window_desc}）禁止使用{tech.canonical}。{fp.reason}"
                        )
                        violations.append(violation)
                        logger.debug(f"时间窗口违规: {tech.canonical} 在 {ci_name} 期间")

        return violations

    def check_all(
        self,
        prescription: PrescriptionCheckContext,
        kb: Optional[KnowledgeBaseLoader] = None,
        cross_prescriptions: Optional[List[PrescriptionCheckContext]] = None
    ) -> List[RuleViolation]:
        """执行所有检查

        综合执行单处方互斥、参数边界、时间窗口检查，
        以及可选的跨处方互斥检查。

        Args:
            prescription: 处方检查上下文
            kb: 知识库加载器
            cross_prescriptions: 其他处方列表（用于跨处方检查）

        Returns:
            所有违规记录列表
        """
        all_violations = []

        # 单处方互斥检查
        all_violations.extend(self.check_single_prescription(prescription, kb))

        # 参数边界检查
        all_violations.extend(self.check_parameter_bounds(prescription, kb))

        # 时间窗口检查
        all_violations.extend(self.check_timing_windows(prescription, kb))

        # 跨处方互斥检查
        if cross_prescriptions:
            # 将当前处方加入列表
            all_prescriptions = [prescription] + cross_prescriptions
            all_violations.extend(self.check_cross_prescription(all_prescriptions, kb))

        return all_violations

    def _get_patient_contraindication_ids(self, prescription: PrescriptionCheckContext) -> List[str]:
        """从处方中提取患者禁忌证ID列表

        Args:
            prescription: 处方检查上下文

        Returns:
            禁忌证ID列表
        """
        ci_ids = []

        for diag in prescription.diagnoses:
            if diag.contraindication_id:
                ci_ids.append(diag.contraindication_id)

        return ci_ids

    def _get_parameter_violation_severity(
        self,
        param_value: float,
        bound: ParameterBound
    ) -> str:
        """根据参数偏离程度判断严重程度

        Args:
            param_value: 实际参数值
            bound: 参数边界定义

        Returns:
            严重程度字符串
        """
        # 计算偏离比例
        range_size = bound.max - bound.min
        if range_size <= 0:
            range_size = bound.max

        deviation = (param_value - bound.max) / range_size

        if deviation > 0.5:
            return "critical"
        elif deviation > 0.2:
            return "high"
        elif deviation > 0.1:
            return "medium"
        else:
            return "low"

    def _format_timing_window(self, window: TimingWindow) -> str:
        """格式化时间窗口描述

        Args:
            window: 时间窗口定义

        Returns:
            格式化的描述字符串
        """
        if window.window_days:
            return f"{window.window_days}天内"
        elif window.window_hours:
            return f"{window.window_hours}小时内"
        else:
            return "特定期间"

    def get_violation_summary(
        self,
        violations: List[RuleViolation]
    ) -> Dict[str, Any]:
        """生成违规摘要

        Args:
            violations: 违规记录列表

        Returns:
            包含统计信息的字典
        """
        if not violations:
            return {
                "total": 0,
                "by_type": {},
                "by_severity": {"critical": 0, "high": 0, "medium": 0, "low": 0},
                "risk_score": 0,
            }

        by_type: Dict[str, int] = {}
        by_severity: Dict[str, int] = {"critical": 0, "high": 0, "medium": 0, "low": 0}
        total_score = 0

        for v in violations:
            by_type[v.violation_type] = by_type.get(v.violation_type, 0) + 1
            by_severity[v.severity] = by_severity.get(v.severity, 0) + 1
            total_score += self.SEVERITY_SCORES.get(v.severity, 0)

        return {
            "total": len(violations),
            "by_type": by_type,
            "by_severity": by_severity,
            "risk_score": total_score,
        }


# 便捷函数
def check_prescription_safety(
    nlp_result: Dict[str, Any],
    kb_path: str,
    patient_id: str = "",
    cross_prescriptions: Optional[List[Dict[str, Any]]] = None
) -> List[Dict[str, Any]]:
    """便捷函数：检查处方安全性

    Args:
        nlp_result: NLP抽取引擎的输出
        kb_path: 知识库文件路径
        patient_id: 患者ID
        cross_prescriptions: 其他处方的NLP结果列表

    Returns:
        违规记录字典列表
    """
    # 加载知识库
    kb = KnowledgeBaseLoader(kb_path)
    kb.load_yaml()

    # 创建检查引擎
    engine = RulesEngine(kb)

    # 创建当前处方上下文
    prescription = PrescriptionCheckContext.from_nlp_result(
        nlp_result, patient_id=patient_id, raw_text=""
    )

    # 创建跨处方上下文
    cross_contexts = []
    if cross_prescriptions:
        for cp in cross_prescriptions:
            cross_contexts.append(
                PrescriptionCheckContext.from_nlp_result(cp)
            )

    # 执行检查
    violations = engine.check_all(prescription, kb, cross_contexts)

    return [v.to_dict() for v in violations]


if __name__ == "__main__":
    # 简单测试
    logging.basicConfig(level=logging.INFO)

    from pathlib import Path

    # 尝试加载知识库
    kb_path = Path(__file__).parent.parent.parent / "data" / "knowledge_base.yaml"
    if not kb_path.exists():
        print(f"知识库文件不存在: {kb_path}")
        exit(1)

    kb = KnowledgeBaseLoader(str(kb_path))
    kb.load_yaml()

    # 创建规则引擎
    engine = RulesEngine(kb)

    # 测试用例
    test_cases = [
        {
            "name": "急性骨折+冲击波（高风险）",
            "text": "患者左肱骨骨折急性期，行体外冲击波治疗，强度3.5bar，频率12Hz",
        },
        {
            "name": "正常处方",
            "text": "患者右膝关节僵硬，行超声波治疗，强度1.5W/cm²，时间10分钟",
        },
        {
            "name": "参数超界",
            "text": "患者腰部疼痛，行超短波治疗，剂量120W（超出上限100W），时间20分钟",
        },
        {
            "name": "跨技术互斥",
            "text": "患者左肩周炎，同时行超短波和短波治疗",
        },
    ]

    from nlp_extractor import PrescriptionNLPExtractor

    extractor = PrescriptionNLPExtractor(kb)

    print("=" * 60)
    print("规则引擎测试")
    print("=" * 60)

    for case in test_cases:
        print(f"\n【{case['name']}】")
        print(f"原文: {case['text']}")

        # NLP提取
        nlp_result = extractor.extract_all(case["text"])
        print(f"提取技术: {[t.canonical for t in nlp_result['techniques']]}")
        print(f"提取诊断: {[d.name for d in nlp_result['diagnoses']]}")

        # 创建检查上下文
        prescription = PrescriptionCheckContext.from_nlp_result(
            nlp_result, raw_text=case["text"]
        )

        # 执行所有检查
        violations = engine.check_all(prescription, kb)

        if violations:
            print(f"发现 {len(violations)} 项违规:")
            for v in violations:
                print(f"  - [{v.severity.upper()}] {v.message}")
        else:
            print("未发现违规")

    # 测试跨处方互斥
    print("\n【跨处方互斥测试】")
    prescriptions = [
        PrescriptionCheckContext.from_nlp_result(
            extractor.extract_all("患者左膝行超短波治疗，剂量80W，时间20分钟")
        ),
        PrescriptionCheckContext.from_nlp_result(
            extractor.extract_all("同一患者右膝行短波治疗，剂量60W，时间20分钟")
        ),
    ]

    cross_violations = engine.check_cross_prescription(prescriptions, kb)
    if cross_violations:
        print(f"发现 {len(cross_violations)} 项跨处方互斥:")
        for v in cross_violations:
            print(f"  - [{v.severity.upper()}] {v.message}")
    else:
        print("未发现跨处方互斥")