"""康复处方安全卫士 - 禁忌知识图谱加载模块"""

import os
import yaml
import logging
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple, Any
from dataclasses import dataclass, field

try:
    from .knowledge_base_validator import ForbiddenPatternValidator, validate_knowledge_base_file
except ImportError:
    from knowledge_base_validator import ForbiddenPatternValidator, validate_knowledge_base_file

logger = logging.getLogger(__name__)


@dataclass
class Technique:
    """康复技术定义"""
    id: str
    canonical: str
    aliases: List[str]
    category: str


@dataclass
class Contraindication:
    """禁忌证定义"""
    id: str
    name: str
    description: str
    severity: str


@dataclass
class ForbiddenPair:
    """互斥规则定义"""
    technique_id: str
    contraindication_ids: List[str]
    reason: str
    severity: str


@dataclass
class CrossForbiddenPair:
    """跨技术互斥规则"""
    techniques: List[str]
    reason: str
    severity: str
    condition: str


@dataclass
class ParameterBound:
    """参数边界定义"""
    name: str
    unit: str
    min: float
    max: float
    recommended_max: float
    description: str


@dataclass
class TechniqueParameterBounds:
    """技术参数边界集合"""
    technique_id: str
    parameters: List[ParameterBound]


@dataclass
class TimingWindow:
    """时间窗口定义"""
    contraindication_id: str
    description: str
    window_days: Optional[int] = None
    window_hours: Optional[int] = None
    severity: str = "high"


@dataclass
class RiskLevelInfo:
    """风险等级信息"""
    description: str
    action: str
    color: str


class KnowledgeBaseLoader:
    """禁忌知识图谱加载器

    负责加载、校验和管理康复理疗禁忌知识图谱。

    Usage:
        kb = KnowledgeBaseLoader()
        kb.load_yaml("data/knowledge_base.yaml")
        pairs = kb.get_forbidden_pairs("tech_001")
        bounds = kb.get_parameter_bounds("tech_001")
    """

    def __init__(self, kb_path: Optional[str] = None):
        """初始化知识库加载器

        Args:
            kb_path: 知识库YAML文件路径，若为None则使用默认路径
        """
        self._kb_path = kb_path
        self._data: Dict[str, Any] = {}
        self._techniques: Dict[str, Technique] = {}
        self._contraindications: Dict[str, Contraindication] = {}
        self._forbidden_pairs: List[ForbiddenPair] = []
        self._cross_forbidden_pairs: List[CrossForbiddenPair] = []
        self._parameter_bounds: Dict[str, TechniqueParameterBounds] = {}
        self._timing_windows: Dict[str, TimingWindow] = {}
        self._risk_levels: Dict[str, RiskLevelInfo] = {}
        self._technique_alias_map: Dict[str, str] = {}  # alias -> canonical id
        self._loaded: bool = False

    def load_yaml(self, kb_path: Optional[str] = None, validate: bool = True) -> "KnowledgeBaseLoader":
        """从YAML文件加载知识库

        Args:
            kb_path: 知识库YAML文件路径
            validate: 是否在加载前进行Schema校验，默认为True

        Returns:
            self，支持链式调用
        """
        if kb_path:
            self._kb_path = kb_path

        if not self._kb_path:
            raise ValueError("知识库路径未指定")

        path = Path(self._kb_path)
        if not path.exists():
            raise FileNotFoundError(f"知识库文件不存在: {path}")

        logger.info(f"加载知识库: {path}")

        # 加载前先进行Schema校验
        if validate:
            validator = ForbiddenPatternValidator(str(path))
            is_valid, errors = validator.validate_file()
            if not is_valid:
                error_msg = f"知识库校验失败:\n{validator.format_errors_for_display()}"
                logger.error(error_msg)
                raise ValueError(error_msg)
            logger.info("知识库Schema校验通过")

        with open(path, "r", encoding="utf-8") as f:
            self._data = yaml.safe_load(f)

        self._parse_techniques()
        self._parse_contraindications()
        self._parse_forbidden_pairs()
        self._parse_cross_forbidden_pairs()
        self._parse_parameter_bounds()
        self._parse_timing_windows()
        self._parse_risk_levels()

        self._loaded = True
        logger.info(f"知识库加载完成: {len(self._techniques)} 技术, {len(self._contraindications)} 禁忌证, {len(self._forbidden_pairs)} 互斥规则")

        return self

    def reload(self) -> "KnowledgeBaseLoader":
        """热重载知识库（文件变更后重新加载）"""
        if not self._kb_path:
            raise ValueError("知识库路径未指定")
        logger.info("热重载知识库...")
        return self.load_yaml(self._kb_path)

    def validate_schema(self) -> Tuple[bool, List[str]]:
        """校验知识库Schema合法性

        Returns:
            (是否通过校验, 错误信息列表)
        """
        errors: List[str] = []

        # 校验meta
        if "meta" not in self._data:
            errors.append("缺少 meta 字段")
        else:
            meta = self._data["meta"]
            if "version" not in meta:
                errors.append("meta 缺少 version 字段")

        # 校验技术词典
        if "techniques" not in self._data:
            errors.append("缺少 techniques 字段")
        else:
            tech_errors = self._validate_technique_names()
            errors.extend(tech_errors)

        # 校验禁忌证词典
        if "contraindications" not in self._data:
            errors.append("缺少 contraindications 字段")
        else:
            ci_errors = self._validate_contraindication_ids()
            errors.extend(ci_errors)

        # 校验互斥规则
        if "forbidden_pairs" not in self._data:
            errors.append("缺少 forbidden_pairs 字段")

        # 校验参数边界
        if "parameter_bounds" not in self._data:
            errors.append("缺少 parameter_bounds 字段")
        else:
            bound_errors = self._validate_parameter_bounds()
            errors.extend(bound_errors)

        # 校验时间窗口
        if "timing_windows" not in self._data:
            errors.append("缺少 timing_windows 字段")
        else:
            timing_errors = self._validate_timing_windows()
            errors.extend(timing_errors)

        return (len(errors) == 0, errors)

    def _validate_technique_names(self) -> List[str]:
        """校验技术名称是否存在重复或无效"""
        errors = []
        seen_ids: Set[str] = set()
        seen_aliases: Set[str] = set()

        for tech in self._data.get("techniques", []):
            tech_id = tech.get("id", "")
            if not tech_id:
                errors.append("技术缺少 id 字段")
                continue

            if tech_id in seen_ids:
                errors.append(f"技术ID重复: {tech_id}")
            seen_ids.add(tech_id)

            canonical = tech.get("canonical", "")
            if not canonical:
                errors.append(f"技术 {tech_id} 缺少 canonical 名称")

            for alias in tech.get("aliases", []):
                if alias in seen_aliases:
                    errors.append(f"技术别名重复: '{alias}'")
                seen_aliases.add(alias)

        return errors

    def _validate_contraindication_ids(self) -> List[str]:
        """校验禁忌证ID有效性"""
        errors = []
        seen_ids: Set[str] = set()

        for ci in self._data.get("contraindications", []):
            ci_id = ci.get("id", "")
            if not ci_id:
                errors.append("禁忌证缺少 id 字段")
                continue

            if ci_id in seen_ids:
                errors.append(f"禁忌证ID重复: {ci_id}")
            seen_ids.add(ci_id)

            severity = ci.get("severity", "")
            if severity not in ("critical", "high", "medium", "low"):
                errors.append(f"禁忌证 {ci_id} 的 severity 无效: {severity}")

        return errors

    def _validate_parameter_bounds(self) -> List[str]:
        """校验参数边界数值"""
        errors = []
        tech_ids = {tech.id for tech in self._techniques.values()}

        for bound in self._data.get("parameter_bounds", []):
            tech_id = bound.get("technique_id", "")
            if tech_id not in tech_ids:
                errors.append(f"参数边界引用了不存在的技术ID: {tech_id}")
                continue

            for param in bound.get("parameters", []):
                if param.get("min", 0) > param.get("max", 0):
                    errors.append(f"技术 {tech_id} 参数 {param.get('name')} 的 min > max")
                if param.get("recommended_max", 0) > param.get("max", 0):
                    errors.append(f"技术 {tech_id} 参数 {param.get('name')} 的 recommended_max > max")

        return errors

    def _validate_timing_windows(self) -> List[str]:
        """校验时间窗口数值"""
        errors = []
        ci_ids = {ci.id for ci in self._contraindications.values()}

        for window in self._data.get("timing_windows", []):
            ci_id = window.get("contraindication_id", "")
            if ci_id not in ci_ids:
                errors.append(f"时间窗口引用了不存在的禁忌证ID: {ci_id}")

            has_days = window.get("window_days") is not None
            has_hours = window.get("window_hours") is not None
            if not has_days and not has_hours:
                errors.append(f"时间窗口 {ci_id} 缺少 window_days 或 window_hours")

            severity = window.get("severity", "")
            if severity and severity not in ("critical", "high", "medium", "low"):
                errors.append(f"时间窗口 {ci_id} 的 severity 无效: {severity}")

        return errors

    def _parse_techniques(self) -> None:
        """解析技术词典"""
        self._techniques.clear()
        self._technique_alias_map.clear()

        for tech_data in self._data.get("techniques", []):
            tech = Technique(
                id=tech_data["id"],
                canonical=tech_data["canonical"],
                aliases=tech_data.get("aliases", []),
                category=tech_data.get("category", "")
            )
            self._techniques[tech.id] = tech

            # 建立别名映射
            for alias in tech.aliases:
                self._technique_alias_map[alias] = tech.id
                self._technique_alias_map[alias.replace(" ", "")] = tech.id  # 去空格

    def _parse_contraindications(self) -> None:
        """解析禁忌证词典"""
        self._contraindications.clear()

        for ci_data in self._data.get("contraindications", []):
            ci = Contraindication(
                id=ci_data["id"],
                name=ci_data["name"],
                description=ci_data.get("description", ""),
                severity=ci_data.get("severity", "medium")
            )
            self._contraindications[ci.id] = ci

    def _parse_forbidden_pairs(self) -> None:
        """解析互斥规则"""
        self._forbidden_pairs.clear()

        for pair_data in self._data.get("forbidden_pairs", []):
            pair = ForbiddenPair(
                technique_id=pair_data["technique_id"],
                contraindication_ids=pair_data.get("contraindication_ids", []),
                reason=pair_data.get("reason", ""),
                severity=pair_data.get("severity", "high")
            )
            self._forbidden_pairs.append(pair)

    def _parse_cross_forbidden_pairs(self) -> None:
        """解析跨技术互斥规则"""
        self._cross_forbidden_pairs.clear()

        for pair_data in self._data.get("cross_forbidden_pairs", []):
            pair = CrossForbiddenPair(
                techniques=pair_data.get("techniques", []),
                reason=pair_data.get("reason", ""),
                severity=pair_data.get("severity", "medium"),
                condition=pair_data.get("condition", "")
            )
            self._cross_forbidden_pairs.append(pair)

    def _parse_parameter_bounds(self) -> None:
        """解析参数边界"""
        self._parameter_bounds.clear()

        for bound_data in self._data.get("parameter_bounds", []):
            tech_id = bound_data["technique_id"]
            params = [
                ParameterBound(
                    name=p["name"],
                    unit=p["unit"],
                    min=p["min"],
                    max=p["max"],
                    recommended_max=p.get("recommended_max", p["max"]),
                    description=p.get("description", "")
                )
                for p in bound_data.get("parameters", [])
            ]
            self._parameter_bounds[tech_id] = TechniqueParameterBounds(
                technique_id=tech_id,
                parameters=params
            )

    def _parse_timing_windows(self) -> None:
        """解析时间窗口"""
        self._timing_windows.clear()

        for window_data in self._data.get("timing_windows", []):
            window = TimingWindow(
                contraindication_id=window_data["contraindication_id"],
                description=window_data.get("description", ""),
                window_days=window_data.get("window_days"),
                window_hours=window_data.get("window_hours"),
                severity=window_data.get("severity", "high")
            )
            self._timing_windows[window.contraindication_id] = window

    def _parse_risk_levels(self) -> None:
        """解析风险等级定义"""
        self._risk_levels.clear()

        for level, info in self._data.get("risk_levels", {}).items():
            self._risk_levels[level] = RiskLevelInfo(
                description=info.get("description", ""),
                action=info.get("action", ""),
                color=info.get("color", "")
            )

    def get_forbidden_pairs(self, technique_id: str) -> List[ForbiddenPair]:
        """获取指定技术的所有互斥规则

        Args:
            technique_id: 技术ID

        Returns:
            互斥规则列表
        """
        return [fp for fp in self._forbidden_pairs if fp.technique_id == technique_id]

    def get_contraindication_forbidden_pairs(self, contraindication_id: str) -> List[ForbiddenPair]:
        """获取指定禁忌证的所有互斥规则

        Args:
            contraindication_id: 禁忌证ID

        Returns:
            互斥规则列表
        """
        return [
            fp for fp in self._forbidden_pairs
            if contraindication_id in fp.contraindication_ids
        ]

    def is_technique_forbidden(
        self, technique_id: str, contraindication_ids: List[str]
    ) -> Tuple[bool, List[str]]:
        """检查技术是否在给定禁忌证下被禁用

        Args:
            technique_id: 技术ID
            contraindication_ids: 禁忌证ID列表

        Returns:
            (是否禁止, 触发的禁忌证ID列表)
        """
        triggered: List[str] = []
        for fp in self._forbidden_pairs:
            if fp.technique_id == technique_id:
                for ci_id in contraindication_ids:
                    if ci_id in fp.contraindication_ids:
                        triggered.append(ci_id)

        return (len(triggered) > 0, triggered)

    def get_cross_forbidden_pairs(self) -> List[CrossForbiddenPair]:
        """获取所有跨技术互斥规则"""
        return self._cross_forbidden_pairs

    def get_parameter_bounds(self, technique_id: str) -> Optional[TechniqueParameterBounds]:
        """获取技术的参数边界

        Args:
            technique_id: 技术ID

        Returns:
            参数边界定义，若不存在则返回None
        """
        return self._parameter_bounds.get(technique_id)

    def get_timing_window(self, contraindication_id: str) -> Optional[TimingWindow]:
        """获取禁忌证的时间窗口

        Args:
            contraindication_id: 禁忌证ID

        Returns:
            时间窗口定义，若不存在则返回None
        """
        return self._timing_windows.get(contraindication_id)

    def get_technique(self, technique_id: str) -> Optional[Technique]:
        """获取技术定义"""
        return self._techniques.get(technique_id)

    def get_technique_by_alias(self, alias: str) -> Optional[Technique]:
        """通过别名获取技术定义

        Args:
            alias: 技术别名（如"冲击波"、"超短波"）

        Returns:
            技术定义，若不存在则返回None
        """
        tech_id = self._technique_alias_map.get(alias)
        if tech_id:
            return self._techniques.get(tech_id)
        return None

    def get_contraindication(self, ci_id: str) -> Optional[Contraindication]:
        """获取禁忌证定义"""
        return self._contraindications.get(ci_id)

    def get_risk_level_info(self, severity: str) -> Optional[RiskLevelInfo]:
        """获取风险等级信息"""
        return self._risk_levels.get(severity)

    def get_all_techniques(self) -> List[Technique]:
        """获取所有技术定义"""
        return list(self._techniques.values())

    def get_all_contraindications(self) -> List[Contraindication]:
        """获取所有禁忌证定义"""
        return list(self._contraindications.values())

    def get_all_forbidden_pairs(self) -> List[ForbiddenPair]:
        """获取所有互斥规则"""
        return self._forbidden_pairs

    def is_loaded(self) -> bool:
        """检查知识库是否已加载"""
        return self._loaded

    def get_stats(self) -> Dict[str, int]:
        """获取知识库统计信息"""
        return {
            "techniques": len(self._techniques),
            "contraindications": len(self._contraindications),
            "forbidden_pairs": len(self._forbidden_pairs),
            "cross_forbidden_pairs": len(self._cross_forbidden_pairs),
            "parameter_bounds": len(self._parameter_bounds),
            "timing_windows": len(self._timing_windows),
        }


# 模块级别的默认加载器实例
_default_loader: Optional[KnowledgeBaseLoader] = None


def get_default_loader(kb_path: Optional[str] = None) -> KnowledgeBaseLoader:
    """获取默认知识库加载器（单例模式）

    Args:
        kb_path: 知识库路径，首次调用时需要指定

    Returns:
        知识库加载器实例
    """
    global _default_loader
    if _default_loader is None:
        _default_loader = KnowledgeBaseLoader(kb_path)
        if kb_path:
            _default_loader.load_yaml()
    elif kb_path:
        _default_loader._kb_path = kb_path
        _default_loader.reload()
    return _default_loader


def reset_default_loader() -> None:
    """重置默认加载器"""
    global _default_loader
    _default_loader = None
