"""康复处方安全卫士 - 同义词词典单元测试

测试 SynonymDictionary 类的各项功能：
- 词典加载（YAML/JSON）
- 标准名称查询
- 运行时同义词扩展
- 模糊映射
- 诊断同义词
"""

import json
import tempfile
from pathlib import Path

import pytest
import yaml

from python.src.synonym_dictionary import (
    SynonymDictionary,
    create_default_dictionary,
    load_from_knowledge_base,
)


class TestSynonymDictionary:
    """SynonymDictionary 单元测试"""

    @pytest.fixture
    def sample_yaml_dict(self):
        """创建示例 YAML 词典"""
        return {
            "meta": {"version": "1.0.0", "description": "测试词典"},
            "synonyms": {
                "体外冲击波治疗": ["冲击波", "ESWT", "体外冲击波"],
                "超短波透热疗法": ["超短波", "USW"],
            },
            "fuzzy_mappings": {
                "理疗": ["超短波透热疗法", "短波透热疗法"],
            },
            "diagnosis_synonyms": {
                "骨折": ["肱骨骨折", "股骨骨折"],
            },
        }

    @pytest.fixture
    def temp_yaml_file(self, sample_yaml_dict, tmp_path):
        """创建临时 YAML 文件"""
        file_path = tmp_path / "test_dict.yaml"
        with open(file_path, "w", encoding="utf-8") as f:
            yaml.dump(sample_yaml_dict, f)
        return str(file_path)

    @pytest.fixture
    def temp_json_file(self, sample_yaml_dict, tmp_path):
        """创建临时 JSON 文件"""
        file_path = tmp_path / "test_dict.json"
        with open(file_path, "w", encoding="utf-8") as f:
            json.dump(sample_yaml_dict, f)
        return str(file_path)

    def test_load_yaml(self, temp_yaml_file):
        """测试 YAML 文件加载"""
        sd = SynonymDictionary()
        assert sd.load_yaml(temp_yaml_file) is True
        assert sd.is_loaded() is True

    def test_load_json(self, temp_json_file):
        """测试 JSON 文件加载"""
        sd = SynonymDictionary()
        assert sd.load_json(temp_json_file) is True
        assert sd.is_loaded() is True

    def test_load_nonexistent_file(self):
        """测试加载不存在的文件"""
        sd = SynonymDictionary()
        assert sd.load("nonexistent.yaml") is False

    def test_get_canonical_name_exact(self, temp_yaml_file):
        """测试精确匹配标准名称"""
        sd = SynonymDictionary()
        sd.load_yaml(temp_yaml_file)

        assert sd.get_canonical_name("体外冲击波治疗") == "体外冲击波治疗"
        assert sd.get_canonical_name("超短波透热疗法") == "超短波透热疗法"

    def test_get_canonical_name_variant(self, temp_yaml_file):
        """测试变体查询标准名称"""
        sd = SynonymDictionary()
        sd.load_yaml(temp_yaml_file)

        assert sd.get_canonical_name("冲击波") == "体外冲击波治疗"
        assert sd.get_canonical_name("ESWT") == "体外冲击波治疗"
        assert sd.get_canonical_name("超短波") == "超短波透热疗法"
        assert sd.get_canonical_name("USW") == "超短波透热疗法"

    def test_get_canonical_name_case_insensitive(self, temp_yaml_file):
        """测试大小写不敏感"""
        sd = SynonymDictionary()
        sd.load_yaml(temp_yaml_file)

        assert sd.get_canonical_name("eswt") == "体外冲击波治疗"
        assert sd.get_canonical_name("ESWT") == "体外冲击波治疗"
        assert sd.get_canonical_name("Usw") == "超短波透热疗法"

    def test_get_canonical_name_not_found(self, temp_yaml_file):
        """测试未找到的变体"""
        sd = SynonymDictionary()
        sd.load_yaml(temp_yaml_file)

        assert sd.get_canonical_name("不存在的技术") is None
        assert sd.get_canonical_name("") is None
        assert sd.get_canonical_name(None) is None

    def test_add_synonym(self):
        """测试运行时添加同义词"""
        sd = SynonymDictionary()

        # 添加新的标准名称和变体
        sd.add_synonym("新技术", ["新称呼", "新名称"])
        assert sd.get_canonical_name("新称呼") == "新技术"
        assert sd.get_canonical_name("新名称") == "新技术"

        # 扩展已有标准名称的同义词
        sd.add_synonym("另一个技术", [])  # 只注册标准名称

    def test_get_all_variants(self, temp_yaml_file):
        """测试获取所有变体"""
        sd = SynonymDictionary()
        sd.load_yaml(temp_yaml_file)

        variants = sd.get_all_variants("体外冲击波治疗")
        assert "体外冲击波治疗" in variants
        assert "冲击波" in variants
        assert "ESWT" in variants

    def test_get_all_variants_not_found(self, temp_yaml_file):
        """测试获取不存在标准名称的变体"""
        sd = SynonymDictionary()
        sd.load_yaml(temp_yaml_file)

        assert sd.get_all_variants("不存在的技术") == []

    def test_fuzzy_mappings(self, temp_yaml_file):
        """测试模糊映射"""
        sd = SynonymDictionary()
        sd.load_yaml(temp_yaml_file)

        candidates = sd.get_fuzzy_candidates("理疗")
        assert "超短波透热疗法" in candidates
        assert "短波透热疗法" in candidates

    def test_diagnosis_synonyms(self, temp_yaml_file):
        """测试诊断同义词"""
        sd = SynonymDictionary()
        sd.load_yaml(temp_yaml_file)

        assert sd.get_diagnosis_category("肱骨骨折") == "骨折"
        assert sd.get_diagnosis_category("股骨骨折") == "骨折"

    def test_statistics(self, temp_yaml_file):
        """测试统计信息"""
        sd = SynonymDictionary()
        sd.load_yaml(temp_yaml_file)

        stats = sd.get_statistics()
        assert stats["loaded"] is True
        assert stats["canonical_count"] == 2
        assert stats["fuzzy_terms"] == 1

    def test_reload(self, temp_yaml_file):
        """测试重新加载"""
        sd = SynonymDictionary()
        sd.load_yaml(temp_yaml_file)
        assert sd.is_loaded() is True

        sd.reload()
        assert sd.is_loaded() is False

        sd.load(temp_yaml_file)
        assert sd.is_loaded() is True

    def test_export_to_dict(self, temp_yaml_file):
        """测试导出为字典"""
        sd = SynonymDictionary()
        sd.load_yaml(temp_yaml_file)

        exported = sd.export_to_dict()
        assert "synonyms" in exported
        assert "fuzzy_mappings" in exported
        assert "体外冲击波治疗" in exported["synonyms"]

    def test_validate(self, temp_yaml_file):
        """测试词典验证"""
        sd = SynonymDictionary()
        sd.load_yaml(temp_yaml_file)

        issues = sd.validate()
        # 正常情况下应为空列表
        assert isinstance(issues, list)


class TestCreateDefaultDictionary:
    """测试创建默认词典"""

    def test_create_default_dictionary(self):
        """测试创建内置默认词典"""
        sd = create_default_dictionary()
        assert sd.is_loaded() is True

        # 测试核心映射
        assert sd.get_canonical_name("冲击波") == "体外冲击波治疗"
        assert sd.get_canonical_name("ESWT") == "体外冲击波治疗"
        assert sd.get_canonical_name("超短波") == "超短波透热疗法"
        assert sd.get_canonical_name("USW") == "超短波透热疗法"
        assert sd.get_canonical_name("PT") == "运动疗法"
        assert sd.get_canonical_name("OT") == "作业治疗"

    def test_default_statistics(self):
        """测试默认词典统计"""
        sd = create_default_dictionary()
        stats = sd.get_statistics()
        assert stats["loaded"] is True
        assert stats["canonical_count"] > 0


class TestLoadFromKnowledgeBase:
    """测试从知识库加载"""

    def test_load_from_knowledge_base_invalid_path(self):
        """测试加载不存在的知识库"""
        sd = load_from_knowledge_base("nonexistent.yaml")
        # 应该返回空词典（不报错）
        assert sd.is_loaded() is False


class TestIntegration:
    """集成测试"""

    def test_full_workflow(self, tmp_path):
        """测试完整工作流"""
        # 1. 创建词典
        sd = create_default_dictionary()

        # 2. 查询各种变体
        assert sd.get_canonical_name("超短波") == "超短波透热疗法"
        assert sd.get_canonical_name("冲击波") == "体外冲击波治疗"

        # 3. 运行时扩展
        sd.add_synonym("超声波治疗", ["超声", "超声波"])

        # 4. 验证扩展生效
        assert sd.get_canonical_name("超声") == "超声波治疗"

        # 5. 导出词典
        exported = sd.export_to_dict()
        assert len(exported["synonyms"]) > 0

        # 6. 保存到临时文件
        temp_file = tmp_path / "exported.yaml"
        with open(temp_file, "w", encoding="utf-8") as f:
            yaml.dump(exported, f, allow_unicode=True, default_flow_style=False)

        # 7. 重新加载
        sd2 = SynonymDictionary()
        sd2.load(str(temp_file))

        # 8. 验证一致性
        assert sd2.get_canonical_name("超短波") == "超短波透热疗法"
        assert sd2.get_canonical_name("冲击波") == "体外冲击波治疗"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])