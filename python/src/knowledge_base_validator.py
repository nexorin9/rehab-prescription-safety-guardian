"""康复处方安全卫士 - 知识库 Schema 校验模块

负责校验知识库 YAML 文件的完整性和合法性，确保腐化的知识库文件
不会导致引擎崩溃。

Usage:
    validator = ForbiddenPatternValidator()
    is_valid, errors = validator.validate_file("data/knowledge_base.yaml")
    if not is_valid:
        for error in errors:
            print(f"错误: {error}")
"""

import os
import yaml
import logging
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple, Any

logger = logging.getLogger(__name__)


class ValidationError:
    """校验错误信息"""

    def __init__(self, error_type: str, message: str, location: Optional[str] = None):
        self.error_type = error_type
        self.message = message
        self.location = location

    def __str__(self) -> str:
        location_str = f" [{self.location}]" if self.location else ""
        return f"[{self.error_type}]{location_str} {self.message}"

    def to_dict(self) -> Dict[str, str]:
        return {
            "error_type": self.error_type,
            "message": self.message,
            "location": self.location or "",
        }


class ForbiddenPatternValidator:
    """知识库 Schema 校验器

    校验知识库 YAML 文件的完整性、合法性和一致性。
    确保技术名称、禁忌证ID、时间窗口数值、参数边界等均合法。

    校验失败时提供友好的错误提示，帮助用户快速定位问题。
    """

    # 合法的严重程度枚举
    VALID_SEVERITIES = {"critical", "high", "medium", "low"}

    # 必填顶层字段
    REQUIRED_TOP_LEVEL_FIELDS = {"meta", "techniques", "contraindications", "forbidden_pairs", "parameter_bounds", "timing_windows", "risk_levels"}

    def __init__(self, kb_path: Optional[str] = None):
        """初始化校验器

        Args:
            kb_path: 知识库文件路径
        """
        self._kb_path = kb_path
        self._data: Dict[str, Any] = {}
        self._errors: List[ValidationError] = []
        self._warnings: List[ValidationError] = []

    def validate_file(self, kb_path: Optional[str] = None) -> Tuple[bool, List[str]]:
        """校验知识库文件

        Args:
            kb_path: 知识库文件路径，若为None则使用初始化时指定的路径

        Returns:
            (是否通过校验, 错误信息列表)
        """
        self._errors.clear()
        self._warnings.clear()

        if kb_path:
            self._kb_path = kb_path

        if not self._kb_path:
            self._add_error("VALIDATION_001", "知识库路径未指定")
            return (False, [str(e) for e in self._errors])

        path = Path(self._kb_path)
        if not path.exists():
            self._add_error("VALIDATION_002", f"知识库文件不存在: {path}")
            return (False, [str(e) for e in self._errors])

        if self._errors:
            return (False, [str(e) for e in self._errors])

        # 加载 YAML
        try:
            with open(path, "r", encoding="utf-8") as f:
                self._data = yaml.safe_load(f)
        except yaml.YAMLError as e:
            self._add_error("VALIDATION_003", f"YAML 解析失败: {e}")
            return (False, [str(e) for e in self._errors])
        except Exception as e:
            self._add_error("VALIDATION_004", f"文件读取失败: {e}")
            return (False, [str(e) for e in self._errors])

        if self._data is None:
            self._add_error("VALIDATION_005", "知识库文件为空")
            return (False, [str(e) for e in self._errors])

        # 执行各项校验
        self._validate_top_level_fields()
        self._validate_meta()
        self._validate_technique_names()
        self._validate_contraindication_ids()
        self._validate_forbidden_pairs()
        self._validate_cross_forbidden_pairs()
        self._validate_parameter_bounds()
        self._validate_timing_windows()
        self._validate_risk_levels()

        # 交叉校验
        self._validate_cross_references()

        return (len(self._errors) == 0, [str(e) for e in self._errors])

    def validate_data(self, data: Dict[str, Any]) -> Tuple[bool, List[str]]:
        """直接校验数据字典（不读取文件）

        Args:
            data: 知识库数据字典

        Returns:
            (是否通过校验, 错误信息列表)
        """
        self._errors.clear()
        self._warnings.clear()
        self._data = data

        if self._data is None:
            self._add_error("VALIDATION_005", "知识库数据为空")
            return (False, [str(e) for e in self._errors])

        self._validate_top_level_fields()
        self._validate_meta()
        self._validate_technique_names()
        self._validate_contraindication_ids()
        self._validate_forbidden_pairs()
        self._validate_cross_forbidden_pairs()
        self._validate_parameter_bounds()
        self._validate_timing_windows()
        self._validate_risk_levels()
        self._validate_cross_references()

        return (len(self._errors) == 0, [str(e) for e in self._errors])

    def get_errors(self) -> List[ValidationError]:
        """获取所有错误"""
        return self._errors

    def get_warnings(self) -> List[ValidationError]:
        """获取所有警告"""
        return self._warnings

    def format_errors_for_display(self) -> str:
        """格式化错误信息用于显示

        Returns:
            格式化的错误字符串
        """
        if not self._errors:
            return "校验通过，无错误"

        lines = [f"共发现 {len(self._errors)} 个错误:\n"]
        for i, error in enumerate(self._errors, 1):
            lines.append(f"  {i}. {str(error)}")
        return "\n".join(lines)

    def _add_error(self, error_type: str, message: str, location: Optional[str] = None) -> None:
        """添加错误"""
        self._errors.append(ValidationError(error_type, message, location))

    def _add_warning(self, error_type: str, message: str, location: Optional[str] = None) -> None:
        """添加警告"""
        self._warnings.append(ValidationError(error_type, message, location))

    def _validate_top_level_fields(self) -> None:
        """校验顶层字段是否存在"""
        if not isinstance(self._data, dict):
            return

        for field in self.REQUIRED_TOP_LEVEL_FIELDS:
            if field not in self._data:
                self._add_error("STRUCT_001", f"缺少必填字段: {field}")

    def _validate_meta(self) -> None:
        """校验 meta 信息"""
        meta = self._data.get("meta", {})
        if not meta:
            self._add_error("META_001", "meta 字段不能为空", "meta")
            return

        if "version" not in meta:
            self._add_error("META_002", "meta 缺少 version 字段", "meta.version")

        if "name" not in meta:
            self._add_warning("META_003", "meta 缺少 name 字段（建议添加）", "meta.name")

    def _validate_technique_names(self) -> None:
        """校验技术名称：ID唯一、名称不为空、别名不重复"""
        techniques = self._data.get("techniques", [])
        if not isinstance(techniques, list):
            self._add_error("TECH_001", "techniques 必须是列表", "techniques")
            return

        if len(techniques) == 0:
            self._add_warning("TECH_002", "techniques 为空（建议至少添加一项技术）", "techniques")
            return

        seen_ids: Set[str] = set()
        seen_aliases: Set[str] = set()

        for idx, tech in enumerate(techniques):
            if not isinstance(tech, dict):
                self._add_error("TECH_003", f"techniques[{idx}] 必须是对象", f"techniques[{idx}]")
                continue

            tech_id = tech.get("id", "")
            if not tech_id:
                self._add_error("TECH_004", f"techniques[{idx}] 缺少 id 字段", f"techniques[{idx}].id")
                continue

            if tech_id in seen_ids:
                self._add_error("TECH_005", f"技术ID重复: {tech_id}", f"techniques[{idx}].id")
            seen_ids.add(tech_id)

            canonical = tech.get("canonical", "")
            if not canonical:
                self._add_error("TECH_006", f"技术 {tech_id} 缺少 canonical 名称", f"techniques[{idx}].canonical")

            # 校验别名
            aliases = tech.get("aliases", [])
            if not isinstance(aliases, list):
                self._add_warning("TECH_007", f"技术 {tech_id} 的 aliases 应为列表", f"techniques[{idx}].aliases")

            for alias in aliases:
                if not isinstance(alias, str):
                    self._add_warning("TECH_008", f"技术 {tech_id} 的别名包含非字符串值", f"techniques[{idx}].aliases")
                    continue
                if alias in seen_aliases:
                    self._add_warning("TECH_009", f"技术别名重复: '{alias}'", f"techniques[{idx}].aliases")
                seen_aliases.add(alias)

    def _validate_contraindication_ids(self) -> None:
        """校验禁忌证ID有效性"""
        contraindications = self._data.get("contraindications", [])
        if not isinstance(contraindications, list):
            self._add_error("CI_001", "contraindications 必须是列表", "contraindications")
            return

        if len(contraindications) == 0:
            self._add_warning("CI_002", "contraindications 为空（建议至少添加一项禁忌证）", "contraindications")
            return

        seen_ids: Set[str] = set()

        for idx, ci in enumerate(contraindications):
            if not isinstance(ci, dict):
                self._add_error("CI_003", f"contraindications[{idx}] 必须是对象", f"contraindications[{idx}]")
                continue

            ci_id = ci.get("id", "")
            if not ci_id:
                self._add_error("CI_004", f"contraindications[{idx}] 缺少 id 字段", f"contraindications[{idx}].id")
                continue

            if ci_id in seen_ids:
                self._add_error("CI_005", f"禁忌证ID重复: {ci_id}", f"contraindications[{idx}].id")
            seen_ids.add(ci_id)

            # 校验 severity
            severity = ci.get("severity", "")
            if severity and severity not in self.VALID_SEVERITIES:
                self._add_error(
                    "CI_006",
                    f"禁忌证 {ci_id} 的 severity 无效: {severity}（有效值: {', '.join(self.VALID_SEVERITIES)}）",
                    f"contraindications[{idx}].severity"
                )

    def _validate_forbidden_pairs(self) -> None:
        """校验互斥规则"""
        forbidden_pairs = self._data.get("forbidden_pairs", [])
        if not isinstance(forbidden_pairs, list):
            self._add_error("FP_001", "forbidden_pairs 必须是列表", "forbidden_pairs")
            return

        # 先收集所有合法的技术ID和禁忌证ID
        tech_ids = {tech.get("id") for tech in self._data.get("techniques", []) if tech.get("id")}
        ci_ids = {ci.get("id") for ci in self._data.get("contraindications", []) if ci.get("id")}

        for idx, pair in enumerate(forbidden_pairs):
            if not isinstance(pair, dict):
                self._add_error("FP_002", f"forbidden_pairs[{idx}] 必须是对象", f"forbidden_pairs[{idx}]")
                continue

            technique_id = pair.get("technique_id", "")
            if not technique_id:
                self._add_error("FP_003", f"forbidden_pairs[{idx}] 缺少 technique_id", f"forbidden_pairs[{idx}].technique_id")
                continue

            if technique_id not in tech_ids:
                self._add_error("FP_004", f"互斥规则引用了不存在的技术ID: {technique_id}", f"forbidden_pairs[{idx}].technique_id")

            contraindication_ids = pair.get("contraindication_ids", [])
            if not isinstance(contraindication_ids, list):
                self._add_error("FP_005", f"互斥规则 {technique_id} 的 contraindication_ids 必须是列表", f"forbidden_pairs[{idx}].contraindication_ids")
            else:
                for ci_id in contraindication_ids:
                    if ci_id not in ci_ids:
                        self._add_error("FP_006", f"互斥规则 {technique_id} 引用了不存在的禁忌证ID: {ci_id}", f"forbidden_pairs[{idx}].contraindication_ids")

            # 校验 severity
            severity = pair.get("severity", "")
            if severity and severity not in self.VALID_SEVERITIES:
                self._add_error(
                    "FP_007",
                    f"互斥规则 {technique_id} 的 severity 无效: {severity}",
                    f"forbidden_pairs[{idx}].severity"
                )

    def _validate_cross_forbidden_pairs(self) -> None:
        """校验跨技术互斥规则"""
        cross_pairs = self._data.get("cross_forbidden_pairs", [])
        if not isinstance(cross_pairs, list):
            self._add_error("CFP_001", "cross_forbidden_pairs 必须是列表", "cross_forbidden_pairs")
            return

        # 收集所有合法的技术ID
        tech_ids = {tech.get("id") for tech in self._data.get("techniques", []) if tech.get("id")}

        for idx, pair in enumerate(cross_pairs):
            if not isinstance(pair, dict):
                self._add_error("CFP_002", f"cross_forbidden_pairs[{idx}] 必须是对象", f"cross_forbidden_pairs[{idx}]")
                continue

            techniques = pair.get("techniques", [])
            if not isinstance(techniques, list) or len(techniques) < 2:
                self._add_error("CFP_003", f"跨技术互斥规则 {idx} 必须包含至少2个技术ID", f"cross_forbidden_pairs[{idx}].techniques")
            else:
                for tech_id in techniques:
                    if tech_id not in tech_ids:
                        self._add_error("CFP_004", f"跨技术互斥规则引用了不存在的技术ID: {tech_id}", f"cross_forbidden_pairs[{idx}].techniques")

            severity = pair.get("severity", "")
            if severity and severity not in self.VALID_SEVERITIES:
                self._add_error(
                    "CFP_005",
                    f"跨技术互斥规则 {idx} 的 severity 无效: {severity}",
                    f"cross_forbidden_pairs[{idx}].severity"
                )

    def _validate_parameter_bounds(self) -> None:
        """校验参数边界数值"""
        parameter_bounds = self._data.get("parameter_bounds", [])
        if not isinstance(parameter_bounds, list):
            self._add_error("PB_001", "parameter_bounds 必须是列表", "parameter_bounds")
            return

        # 收集所有合法的技术ID
        tech_ids = {tech.get("id") for tech in self._data.get("techniques", []) if tech.get("id")}

        for idx, bound in enumerate(parameter_bounds):
            if not isinstance(bound, dict):
                self._add_error("PB_002", f"parameter_bounds[{idx}] 必须是对象", f"parameter_bounds[{idx}]")
                continue

            tech_id = bound.get("technique_id", "")
            if not tech_id:
                self._add_error("PB_003", f"parameter_bounds[{idx}] 缺少 technique_id", f"parameter_bounds[{idx}].technique_id")
                continue

            if tech_id not in tech_ids:
                self._add_error("PB_004", f"参数边界引用了不存在的技术ID: {tech_id}", f"parameter_bounds[{idx}].technique_id")

            parameters = bound.get("parameters", [])
            if not isinstance(parameters, list):
                self._add_error("PB_005", f"参数边界 {tech_id} 的 parameters 必须是列表", f"parameter_bounds[{idx}].parameters")
                continue

            for param_idx, param in enumerate(parameters):
                if not isinstance(param, dict):
                    self._add_error("PB_006", f"参数边界 {tech_id}[{param_idx}] 必须是对象", f"parameter_bounds[{idx}].parameters[{param_idx}]")
                    continue

                param_name = param.get("name", "")
                min_val = param.get("min")
                max_val = param.get("max")
                rec_max = param.get("recommended_max")

                if min_val is None or max_val is None:
                    self._add_error("PB_007", f"参数 {param_name} 缺少 min 或 max 值", f"parameter_bounds[{idx}].parameters[{param_idx}]")
                    continue

                try:
                    min_val = float(min_val)
                    max_val = float(max_val)
                    if min_val > max_val:
                        self._add_error("PB_008", f"参数 {param_name} 的 min({min_val}) > max({max_val})", f"parameter_bounds[{idx}].parameters[{param_idx}]")
                except (TypeError, ValueError):
                    self._add_error("PB_009", f"参数 {param_name} 的 min/max 必须是数字", f"parameter_bounds[{idx}].parameters[{param_idx}]")

                if rec_max is not None:
                    try:
                        rec_max = float(rec_max)
                        if rec_max > max_val:
                            self._add_warning("PB_010", f"参数 {param_name} 的 recommended_max({rec_max}) > max({max_val})", f"parameter_bounds[{idx}].parameters[{param_idx}]")
                    except (TypeError, ValueError):
                        self._add_warning("PB_011", f"参数 {param_name} 的 recommended_max 必须是数字", f"parameter_bounds[{idx}].parameters[{param_idx}]")

    def _validate_timing_windows(self) -> None:
        """校验时间窗口数值"""
        timing_windows = self._data.get("timing_windows", [])
        if not isinstance(timing_windows, list):
            self._add_error("TW_001", "timing_windows 必须是列表", "timing_windows")
            return

        # 收集所有合法的禁忌证ID
        ci_ids = {ci.get("id") for ci in self._data.get("contraindications", []) if ci.get("id")}

        for idx, window in enumerate(timing_windows):
            if not isinstance(window, dict):
                self._add_error("TW_002", f"timing_windows[{idx}] 必须是对象", f"timing_windows[{idx}]")
                continue

            ci_id = window.get("contraindication_id", "")
            if not ci_id:
                self._add_error("TW_003", f"timing_windows[{idx}] 缺少 contraindication_id", f"timing_windows[{idx}].contraindication_id")
                continue

            if ci_id not in ci_ids:
                self._add_error("TW_004", f"时间窗口引用了不存在的禁忌证ID: {ci_id}", f"timing_windows[{idx}].contraindication_id")

            has_days = window.get("window_days") is not None
            has_hours = window.get("window_hours") is not None

            if not has_days and not has_hours:
                self._add_error("TW_005", f"时间窗口 {ci_id} 缺少 window_days 或 window_hours", f"timing_windows[{idx}]")

            if has_days:
                try:
                    days = int(window.get("window_days"))
                    if days <= 0:
                        self._add_error("TW_006", f"时间窗口 {ci_id} 的 window_days 必须为正数", f"timing_windows[{idx}].window_days")
                except (TypeError, ValueError):
                    self._add_error("TW_007", f"时间窗口 {ci_id} 的 window_days 必须是整数", f"timing_windows[{idx}].window_days")

            if has_hours:
                try:
                    hours = int(window.get("window_hours"))
                    if hours <= 0:
                        self._add_error("TW_008", f"时间窗口 {ci_id} 的 window_hours 必须为正数", f"timing_windows[{idx}].window_hours")
                except (TypeError, ValueError):
                    self._add_error("TW_009", f"时间窗口 {ci_id} 的 window_hours 必须是整数", f"timing_windows[{idx}].window_hours")

            severity = window.get("severity", "")
            if severity and severity not in self.VALID_SEVERITIES:
                self._add_error(
                    "TW_010",
                    f"时间窗口 {ci_id} 的 severity 无效: {severity}",
                    f"timing_windows[{idx}].severity"
                )

    def _validate_risk_levels(self) -> None:
        """校验风险等级定义"""
        risk_levels = self._data.get("risk_levels", {})
        if not isinstance(risk_levels, dict):
            self._add_error("RL_001", "risk_levels 必须是对象", "risk_levels")
            return

        for level in risk_levels:
            if level not in self.VALID_SEVERITIES:
                self._add_warning("RL_002", f"风险等级 '{level}' 不是标准等级（建议使用: {', '.join(self.VALID_SEVERITIES)}）", f"risk_levels.{level}")

    def _validate_cross_references(self) -> None:
        """校验交叉引用一致性"""
        # 确保所有互斥规则引用的技术都在技术词典中
        # 这个校验已在 _validate_forbidden_pairs 中完成

        # 确保所有时间窗口引用的禁忌证都在禁忌证词典中
        # 这个校验已在 _validate_timing_windows 中完成

        # 检查是否有孤立的技术（定义了但没有任何规则引用）
        tech_ids = {tech.get("id") for tech in self._data.get("techniques", []) if tech.get("id")}
        referenced_tech_ids = set()

        for pair in self._data.get("forbidden_pairs", []):
            referenced_tech_ids.add(pair.get("technique_id"))

        for pair in self._data.get("cross_forbidden_pairs", []):
            for tech_id in pair.get("techniques", []):
                referenced_tech_ids.add(tech_id)

        orphaned_techs = tech_ids - referenced_tech_ids
        if orphaned_techs:
            self._add_warning(
                "REF_001",
                f"以下技术已定义但未被任何规则引用（可能遗漏规则）: {', '.join(orphaned_techs)}",
                "techniques"
            )


def validate_knowledge_base_file(kb_path: str) -> Tuple[bool, List[str]]:
    """便捷函数：校验知识库文件

    Args:
        kb_path: 知识库文件路径

    Returns:
        (是否通过校验, 错误信息列表)
    """
    validator = ForbiddenPatternValidator(kb_path)
    return validator.validate_file()


if __name__ == "__main__":
    # 命令行校验工具
    import argparse

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    parser = argparse.ArgumentParser(description="校验康复处方知识库文件")
    parser.add_argument("kb_path", nargs="?", help="知识库文件路径")
    parser.add_argument("--verbose", "-v", action="store_true", help="显示详细输出")
    args = parser.parse_args()

    if not args.kb_path:
        parser.print_help()
        exit(1)

    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)

    validator = ForbiddenPatternValidator(args.kb_path)
    is_valid, errors = validator.validate_file()

    print("\n" + "=" * 50)
    if is_valid:
        print("✅ 知识库校验通过")
    else:
        print("❌ 知识库校验失败")
        print()
        print(validator.format_errors_for_display())

    if args.verbose and validator.get_warnings():
        print("\n⚠️  警告:")
        for warning in validator.get_warnings():
            print(f"  - {warning}")

    exit(0 if is_valid else 1)
