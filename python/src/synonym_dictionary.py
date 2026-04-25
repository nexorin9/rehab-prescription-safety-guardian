"""康复处方安全卫士 - 康复术语同义词词典

提供康复理疗技术名称的同义词管理功能，支持：
- 加载 YAML/JSON 格式的同义词词典
- 将各种表达变体映射到标准技术名称
- 运行时扩展同义词映射
- 从知识库自动导入技术别名

Usage:
    sd = SynonymDictionary()
    sd.load_yaml("data/synonym_dictionary.yaml")

    # 查询标准名称
    canonical = sd.get_canonical_name("超短波")  # -> "超短波透热疗法"
    canonical = sd.get_canonical_name("ESWT")   # -> "体外冲击波治疗"

    # 运行时添加同义词
    sd.add_synonym("体外冲击波治疗", "新型冲击波")
"""

import json
import logging
import re
from pathlib import Path
from typing import Dict, List, Optional, Set

import yaml

logger = logging.getLogger(__name__)


class SynonymDictionary:
    """康复术语同义词词典管理器

    管理康复理疗技术名称的各种表达变体，提供标准化查询功能。
    支持 YAML/JSON 双格式词典文件，以及运行时动态扩展。
    """

    def __init__(self, dictionary_path: Optional[str] = None):
        """初始化同义词词典管理器

        Args:
            dictionary_path: 词典文件路径（YAML 或 JSON），可选
        """
        self._dictionary_path = dictionary_path
        self._synonyms: Dict[str, Set[str]] = {}  # canonical -> set of variants
        self._reverse_mapping: Dict[str, str] = {}  # variant -> canonical
        self._fuzzy_mappings: Dict[str, List[str]] = {}  # fuzzy term -> possible canonicals
        self._diagnosis_synonyms: Dict[str, List[str]] = {}  # diagnosis category -> variants
        self._loaded = False
        self._meta: Dict = {}

        if dictionary_path:
            self.load(dictionary_path)

    def load(self, path: str) -> bool:
        """加载词典文件

        Args:
            path: 词典文件路径（YAML 或 JSON）

        Returns:
            加载是否成功
        """
        path_obj = Path(path)
        if not path_obj.exists():
            logger.error(f"词典文件不存在: {path}")
            return False

        suffix = path_obj.suffix.lower()
        try:
            if suffix in (".yaml", ".yml"):
                return self.load_yaml(path)
            elif suffix == ".json":
                return self.load_json(path)
            else:
                logger.error(f"不支持的词典格式: {suffix}，支持 .yaml/.yml/.json")
                return False
        except Exception as e:
            logger.error(f"加载词典失败: {e}")
            return False

    def load_yaml(self, path: str) -> bool:
        """从 YAML 文件加载同义词词典

        Args:
            path: YAML 文件路径

        Returns:
            加载是否成功
        """
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)

            return self._parse_dictionary_data(data)
        except yaml.YAMLError as e:
            logger.error(f"YAML 解析失败: {e}")
            return False
        except Exception as e:
            logger.error(f"加载 YAML 文件失败: {e}")
            return False

    def load_json(self, path: str) -> bool:
        """从 JSON 文件加载同义词词典

        Args:
            path: JSON 文件路径

        Returns:
            加载是否成功
        """
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)

            return self._parse_dictionary_data(data)
        except json.JSONDecodeError as e:
            logger.error(f"JSON 解析失败: {e}")
            return False
        except Exception as e:
            logger.error(f"加载 JSON 文件失败: {e}")
            return False

    def _parse_dictionary_data(self, data: Dict) -> bool:
        """解析词典数据

        Args:
            data: 词典字典数据

        Returns:
            解析是否成功
        """
        if not data:
            logger.error("词典数据为空")
            return False

        # 解析元信息
        self._meta = data.get("meta", {})

        # 解析同义词映射
        synonyms_data = data.get("synonyms", {})
        for canonical, variants in synonyms_data.items():
            self.add_synonym(canonical, variants)

        # 解析模糊映射
        self._fuzzy_mappings = data.get("fuzzy_mappings", {})

        # 解析诊断同义词
        diagnosis_data = data.get("diagnosis_synonyms", {})
        for category, variants in diagnosis_data.items():
            if category not in self._diagnosis_synonyms:
                self._diagnosis_synonyms[category] = []
            self._diagnosis_synonyms[category].extend(variants)
            for variant in variants:
                self._diagnosis_synonyms[f"_reverse_{variant}"] = category

        self._loaded = True
        logger.info(f"词典加载成功: {len(self._synonyms)} 个标准技术名称")
        return True

    def add_synonym(self, canonical: str, variants: List[str] = None) -> None:
        """添加同义词映射（运行时扩展）

        Args:
            canonical: 标准技术名称
            variants: 同义词/变体列表，如果为 None 则只注册 canonical 本身
        """
        if canonical not in self._synonyms:
            self._synonyms[canonical] = set()

        # 添加 canonical 本身作为变体（支持精确匹配）
        self._synonyms[canonical].add(canonical)
        self._reverse_mapping[canonical.lower()] = canonical

        # 添加其他变体
        if variants:
            for variant in variants:
                if not variant or not variant.strip():
                    continue
                self._synonyms[canonical].add(variant.strip())
                self._reverse_mapping[variant.strip().lower()] = canonical

    def get_canonical_name(self, variant: str) -> Optional[str]:
        """获取标准技术名称

        Args:
            variant: 技术名称变体（缩写、俗名、全称等）

        Returns:
            标准技术名称，如果未找到返回 None
        """
        if not variant or not variant.strip():
            return None

        variant_clean = variant.strip().lower()

        # 直接查找反向映射
        if variant_clean in self._reverse_mapping:
            return self._reverse_mapping[variant_clean]

        # 模糊匹配（包含关系）
        for fuzzy_term, canonicals in self._fuzzy_mappings.items():
            if fuzzy_term.lower() in variant_clean:
                # 返回第一个候选项（实际应用中可能需要上下文判断）
                return canonicals[0] if canonicals else None

        # 尝试部分匹配
        for stored_variant, canonical in self._reverse_mapping.items():
            if stored_variant in variant_clean or variant_clean in stored_variant:
                return canonical

        return None

    def get_all_variants(self, canonical: str) -> List[str]:
        """获取某个标准技术名称的所有变体

        Args:
            canonical: 标准技术名称

        Returns:
            所有已知变体列表
        """
        if canonical not in self._synonyms:
            return []
        return list(self._synonyms[canonical])

    def get_fuzzy_candidates(self, fuzzy_term: str) -> List[str]:
        """获取模糊术语的可能标准名称列表

        Args:
            fuzzy_term: 模糊术语

        Returns:
            可能的标准技术名称列表
        """
        return self._fuzzy_mappings.get(fuzzy_term, [])

    def get_diagnosis_category(self, variant: str) -> Optional[str]:
        """根据诊断变体获取诊断类别

        Args:
            variant: 诊断变体

        Returns:
            诊断类别
        """
        return self._diagnosis_synonyms.get(f"_reverse_{variant}")

    def is_loaded(self) -> bool:
        """检查词典是否已加载"""
        return self._loaded

    def get_statistics(self) -> Dict:
        """获取词典统计信息

        Returns:
            包含统计数据的字典
        """
        return {
            "loaded": self._loaded,
            "canonical_count": len(self._synonyms),
            "total_variants": sum(len(v) for v in self._synonyms.values()),
            "fuzzy_terms": len(self._fuzzy_mappings),
            "diagnosis_categories": len(self._diagnosis_synonyms) // 2,  # 除去反向映射
            "meta": self._meta,
        }

    def reload(self, path: Optional[str] = None) -> bool:
        """重新加载词典

        Args:
            path: 新的词典路径，如果为 None 则使用初始路径

        Returns:
            重新加载是否成功
        """
        self._synonyms.clear()
        self._reverse_mapping.clear()
        self._fuzzy_mappings.clear()
        self._diagnosis_synonyms.clear()
        self._meta.clear()
        self._loaded = False

        load_path = path or self._dictionary_path
        if load_path:
            return self.load(load_path)
        return True

    def export_to_dict(self) -> Dict:
        """导出词典为字典格式（可用于 JSON）

        Returns:
            词典数据的字典表示
        """
        return {
            "meta": self._meta,
            "synonyms": {k: list(v) for k, v in self._synonyms.items()},
            "fuzzy_mappings": self._fuzzy_mappings,
            "diagnosis_synonyms": self._diagnosis_synonyms,
        }

    def validate(self) -> List[str]:
        """验证词典完整性

        Returns:
            错误/警告列表，空列表表示验证通过
        """
        issues = []

        # 检查是否有同义词定义
        if not self._synonyms:
            issues.append("警告: 词典中没有同义词定义")

        # 检查是否有孤立的变体（变体映射到不存在的标准名称）
        for variant, canonical in self._reverse_mapping.items():
            if canonical not in self._synonyms:
                issues.append(f"错误: 变体 '{variant}' 映射到不存在的标准名称 '{canonical}'")

        # 检查 canonical 是否在 knowledge_base 中（需要外部校验）
        # 这里只做基础验证

        return issues


def load_from_knowledge_base(kb_path: str, output_path: Optional[str] = None) -> SynonymDictionary:
    """从知识库自动导入技术别名创建词典

    Args:
        kb_path: 知识库 YAML 文件路径
        output_path: 可选，输出词典文件路径

    Returns:
        包含知识库别名的同义词词典
    """
    sd = SynonymDictionary()

    try:
        with open(kb_path, "r", encoding="utf-8") as f:
            kb_data = yaml.safe_load(f)

        techniques = kb_data.get("techniques", [])
        for tech in techniques:
            canonical = tech.get("canonical")
            aliases = tech.get("aliases", [])
            if canonical:
                sd.add_synonym(canonical, aliases)

        if output_path:
            export_data = {
                "meta": {
                    "version": "1.0.0",
                    "description": f"从知识库自动生成: {kb_path}",
                    "auto_generated": True,
                },
                "synonyms": {k: list(v) for k, v in sd._synonyms.items()},
                "fuzzy_mappings": {},
                "diagnosis_synonyms": {},
            }
            with open(output_path, "w", encoding="utf-8") as f:
                yaml.dump(export_data, f, allow_unicode=True, default_flow_style=False)

        return sd
    except Exception as e:
        logger.error(f"从知识库创建词典失败: {e}")
        return sd


# 便捷函数
def create_default_dictionary() -> SynonymDictionary:
    """创建内置默认词典

    Returns:
        包含内置默认映射的同义词词典
    """
    sd = SynonymDictionary()

    # 内置核心映射
    default_synonyms = {
        "体外冲击波治疗": ["冲击波", "ESWT", "体外冲击波", "冲击"],
        "超短波透热疗法": ["超短波", "USW", "超短"],
        "短波透热疗法": ["短波", "SW"],
        "微波治疗": ["微波", "MW"],
        "红外线治疗": ["红外线", "IR", "红外"],
        "激光治疗": ["激光", "LT"],
        "超声波治疗": ["超声波", "UST", "超声"],
        "磁疗": ["磁场治疗", "MT", "磁"],
        "电刺激治疗": ["电刺激", "EMS", "NMES", "电疗"],
        "蜡疗": ["石蜡治疗", "WT", "石蜡"],
        "冷疗": ["冰敷", "CT", "冷敷"],
        "牵引治疗": ["牵引", "TR"],
        "手法治疗": ["推拿", "按摩", "MT"],
        "运动疗法": ["运动治疗", "PT", "功能训练"],
        "作业治疗": ["OT", "日常生活训练"],
    }

    for canonical, variants in default_synonyms.items():
        sd.add_synonym(canonical, variants)

    sd._loaded = True
    return sd


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)

    # 测试默认词典
    print("=" * 60)
    print("同义词词典测试")
    print("=" * 60)

    sd = create_default_dictionary()

    test_variants = [
        "超短波",
        "USW",
        "冲击波",
        "ESWT",
        "PT",
        "电疗",
        "超声",
    ]

    print("\n【同义词查询测试】")
    for variant in test_variants:
        canonical = sd.get_canonical_name(variant)
        print(f"  {variant} -> {canonical}")

    print("\n【统计信息】")
    stats = sd.get_statistics()
    for key, value in stats.items():
        print(f"  {key}: {value}")

    # 测试从文件加载
    test_file = "data/synonym_dictionary.yaml"
    if Path(test_file).exists():
        print(f"\n【从文件加载测试】: {test_file}")
        sd2 = SynonymDictionary()
        sd2.load(test_file)
        for variant in test_variants:
            canonical = sd2.get_canonical_name(variant)
            print(f"  {variant} -> {canonical}")