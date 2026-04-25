"""康复处方安全卫士 - 知识库加载器单元测试"""

import pytest
import tempfile
import os
from pathlib import Path

# 添加src目录到路径
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from knowledge_base import (
    KnowledgeBaseLoader,
    Technique,
    Contraindication,
    ForbiddenPair,
    CrossForbiddenPair,
    TimingWindow,
    get_default_loader,
    reset_default_loader
)


# 测试用的小型知识库数据
MINIMAL_KB = """
meta:
  version: "1.0.0"
  name: "测试知识库"

techniques:
  - id: "tech_001"
    canonical: "冲击波"
    aliases: ["冲击波治疗", "ESWT"]
    category: "声光电磁"
  - id: "tech_002"
    canonical: "超短波"
    aliases: ["超短波治疗"]
    category: "声光电磁"

contraindications:
  - id: "ci_001"
    name: "骨折急性期"
    description: "骨折后4周内"
    severity: "high"
  - id: "ci_002"
    name: "心血管支架"
    description: "心脏支架植入后"
    severity: "critical"

forbidden_pairs:
  - technique_id: "tech_001"
    contraindication_ids: ["ci_001", "ci_002"]
    reason: "冲击波对急性骨折和心脏支架有风险"
    severity: "critical"

cross_forbidden_pairs:
  - techniques: ["tech_001", "tech_002"]
    reason: "叠加过热"
    severity: "medium"
    condition: "同部位禁止同时使用"

parameter_bounds:
  - technique_id: "tech_001"
    parameters:
      - name: "强度"
        unit: "bar"
        min: 1.0
        max: 4.0
        recommended_max: 3.0
        description: "冲击波强度"

timing_windows:
  - contraindication_id: "ci_001"
    description: "骨折急性期"
    window_days: 28
    severity: "high"

risk_levels:
  critical:
    description: "绝对禁忌"
    action: "立即禁止"
    color: "red"
  high:
    description: "高风险"
    action: "警告提示"
    color: "orange"
"""


@pytest.fixture
def temp_kb_file():
    """创建临时知识库文件"""
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".yaml",
        encoding="utf-8",
        delete=False
    ) as f:
        f.write(MINIMAL_KB)
        temp_path = f.name

    yield temp_path

    # 清理
    if os.path.exists(temp_path):
        os.unlink(temp_path)


@pytest.fixture
def kb_loader(temp_kb_file):
    """创建知识库加载器实例"""
    loader = KnowledgeBaseLoader(temp_kb_file)
    loader.load_yaml()
    return loader


class TestKnowledgeBaseLoader:
    """知识库加载器测试"""

    def test_load_yaml_success(self, temp_kb_file):
        """测试YAML文件加载成功"""
        loader = KnowledgeBaseLoader(temp_kb_file)
        result = loader.load_yaml()

        assert result.is_loaded() is True
        assert loader.get_stats()["techniques"] == 2
        assert loader.get_stats()["contraindications"] == 2

    def test_load_yaml_file_not_found(self):
        """测试加载不存在的文件"""
        loader = KnowledgeBaseLoader("/nonexistent/path/kb.yaml")

        with pytest.raises(FileNotFoundError):
            loader.load_yaml()

    def test_get_technique(self, kb_loader):
        """测试获取技术定义"""
        tech = kb_loader.get_technique("tech_001")

        assert tech is not None
        assert tech.canonical == "冲击波"
        assert "冲击波治疗" in tech.aliases
        assert tech.category == "声光电磁"

    def test_get_technique_by_alias(self, kb_loader):
        """测试通过别名获取技术"""
        tech = kb_loader.get_technique_by_alias("冲击波治疗")

        assert tech is not None
        assert tech.id == "tech_001"
        assert tech.canonical == "冲击波"

    def test_get_technique_not_found(self, kb_loader):
        """测试获取不存在的技术"""
        tech = kb_loader.get_technique("nonexistent_id")

        assert tech is None

    def test_get_contraindication(self, kb_loader):
        """测试获取禁忌证定义"""
        ci = kb_loader.get_contraindication("ci_001")

        assert ci is not None
        assert ci.name == "骨折急性期"
        assert ci.severity == "high"

    def test_get_forbidden_pairs(self, kb_loader):
        """测试获取技术的互斥规则"""
        pairs = kb_loader.get_forbidden_pairs("tech_001")

        assert len(pairs) == 1
        assert pairs[0].technique_id == "tech_001"
        assert "ci_001" in pairs[0].contraindication_ids
        assert "ci_002" in pairs[0].contraindication_ids
        assert pairs[0].severity == "critical"

    def test_is_technique_forbidden(self, kb_loader):
        """测试检查技术是否被禁用"""
        # 骨折急性期禁用冲击波
        is_forbidden, triggered = kb_loader.is_technique_forbidden(
            "tech_001", ["ci_001"]
        )
        assert is_forbidden is True
        assert "ci_001" in triggered

        # 心血管支架也禁用冲击波
        is_forbidden, triggered = kb_loader.is_technique_forbidden(
            "tech_001", ["ci_002"]
        )
        assert is_forbidden is True
        assert "ci_002" in triggered

        # 无禁忌证时不禁止
        is_forbidden, triggered = kb_loader.is_technique_forbidden(
            "tech_001", []
        )
        assert is_forbidden is False
        assert len(triggered) == 0

    def test_get_parameter_bounds(self, kb_loader):
        """测试获取参数边界"""
        bounds = kb_loader.get_parameter_bounds("tech_001")

        assert bounds is not None
        assert bounds.technique_id == "tech_001"
        assert len(bounds.parameters) == 1

        param = bounds.parameters[0]
        assert param.name == "强度"
        assert param.unit == "bar"
        assert param.min == 1.0
        assert param.max == 4.0
        assert param.recommended_max == 3.0

    def test_get_timing_window(self, kb_loader):
        """测试获取时间窗口"""
        window = kb_loader.get_timing_window("ci_001")

        assert window is not None
        assert window.contraindication_id == "ci_001"
        assert window.window_days == 28
        assert window.severity == "high"

    def test_get_cross_forbidden_pairs(self, kb_loader):
        """测试获取跨技术互斥规则"""
        pairs = kb_loader.get_cross_forbidden_pairs()

        assert len(pairs) == 1
        assert "tech_001" in pairs[0].techniques
        assert "tech_002" in pairs[0].techniques
        assert pairs[0].severity == "medium"

    def test_get_risk_level_info(self, kb_loader):
        """测试获取风险等级信息"""
        info = kb_loader.get_risk_level_info("critical")

        assert info is not None
        assert info.description == "绝对禁忌"
        assert info.action == "立即禁止"
        assert info.color == "red"

    def test_get_all_techniques(self, kb_loader):
        """测试获取所有技术"""
        techniques = kb_loader.get_all_techniques()

        assert len(techniques) == 2
        ids = {t.id for t in techniques}
        assert "tech_001" in ids
        assert "tech_002" in ids

    def test_validate_schema_success(self, kb_loader):
        """测试Schema校验通过"""
        is_valid, errors = kb_loader.validate_schema()

        assert is_valid is True
        assert len(errors) == 0

    def test_reload(self, kb_loader):
        """测试热重载"""
        # 首次加载后stats
        stats_before = kb_loader.get_stats()

        # 热重载
        kb_loader.reload()

        stats_after = kb_loader.get_stats()
        assert stats_before == stats_after

    def test_stats(self, kb_loader):
        """测试统计信息"""
        stats = kb_loader.get_stats()

        assert stats["techniques"] == 2
        assert stats["contraindications"] == 2
        assert stats["forbidden_pairs"] == 1
        assert stats["cross_forbidden_pairs"] == 1
        assert stats["parameter_bounds"] == 1
        assert stats["timing_windows"] == 1


class TestDefaultLoader:
    """默认加载器测试"""

    def setup_method(self):
        """每个测试前重置默认加载器"""
        reset_default_loader()

    def test_get_default_loader(self, temp_kb_file):
        """测试获取默认加载器"""
        loader = get_default_loader(temp_kb_file)

        assert loader is not None
        assert loader.is_loaded() is True

    def test_default_loader_singleton(self, temp_kb_file):
        """测试默认加载器单例模式"""
        loader1 = get_default_loader(temp_kb_file)
        loader2 = get_default_loader()

        assert loader1 is loader2


class TestEdgeCases:
    """边界情况测试"""

    def test_empty_kb_path(self):
        """测试空路径"""
        loader = KnowledgeBaseLoader()

        with pytest.raises(ValueError):
            loader.load_yaml()

    def test_get_nonexistent_technique_by_alias(self, temp_kb_file):
        """测试通过不存在的别名获取技术"""
        loader = KnowledgeBaseLoader(temp_kb_file)
        loader.load_yaml()

        tech = loader.get_technique_by_alias("不存在的技术")
        assert tech is None

    def test_get_parameter_bounds_not_exist(self, temp_kb_file):
        """测试获取不存在的参数边界"""
        loader = KnowledgeBaseLoader(temp_kb_file)
        loader.load_yaml()

        bounds = loader.get_parameter_bounds("nonexistent_tech")
        assert bounds is None
