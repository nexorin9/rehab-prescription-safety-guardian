"""康复处方安全卫士 - 知识库校验器单元测试"""

import pytest
import tempfile
import os
from pathlib import Path

# 添加src目录到路径
import sys
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from knowledge_base_validator import (
    ForbiddenPatternValidator,
    ValidationError,
    validate_knowledge_base_file
)


# 无效的知识库数据（用于测试校验失败）
INVALID_KB_MISSING_META = """
techniques:
  - id: "tech_001"
    canonical: "冲击波"
    aliases: ["ESWT"]
    category: "声光电磁"

contraindications:
  - id: "ci_001"
    name: "骨折急性期"
    description: "骨折后4周内"
    severity: "high"

forbidden_pairs:
  - technique_id: "tech_001"
    contraindication_ids: ["ci_001"]
    reason: "测试"
    severity: "high"

parameter_bounds: []
timing_windows: []
risk_levels: {}
"""

INVALID_KB_DUPLICATE_IDS = """
meta:
  version: "1.0.0"
  name: "测试"

techniques:
  - id: "tech_001"
    canonical: "冲击波"
    aliases: []
    category: "声光电磁"
  - id: "tech_001"
    canonical: "超短波"
    aliases: []
    category: "声光电磁"

contraindications:
  - id: "ci_001"
    name: "骨折急性期"
    description: "测试"
    severity: "high"

forbidden_pairs: []
parameter_bounds: []
timing_windows: []
risk_levels: {}
"""

INVALID_KB_BAD_SEVERITY = """
meta:
  version: "1.0.0"
  name: "测试"

techniques:
  - id: "tech_001"
    canonical: "冲击波"
    aliases: []
    category: "声光电磁"

contraindications:
  - id: "ci_001"
    name: "骨折急性期"
    description: "测试"
    severity: "invalid_severity"

forbidden_pairs: []
parameter_bounds: []
timing_windows: []
risk_levels: {}
"""

INVALID_KB_BAD_PARAMETER_BOUNDS = """
meta:
  version: "1.0.0"
  name: "测试"

techniques:
  - id: "tech_001"
    canonical: "冲击波"
    aliases: []
    category: "声光电磁"

contraindications: []
forbidden_pairs: []
parameter_bounds:
  - technique_id: "tech_001"
    parameters:
      - name: "强度"
        unit: "bar"
        min: 5.0
        max: 2.0
        recommended_max: 3.0
timing_windows: []
risk_levels: {}
"""

INVALID_KB_REFERENCE_NONEXISTENT = """
meta:
  version: "1.0.0"
  name: "测试"

techniques:
  - id: "tech_001"
    canonical: "冲击波"
    aliases: []
    category: "声光电磁"

contraindications:
  - id: "ci_001"
    name: "骨折急性期"
    description: "测试"
    severity: "high"

forbidden_pairs:
  - technique_id: "tech_999"
    contraindication_ids: ["ci_001"]
    reason: "测试"
    severity: "high"

parameter_bounds: []
timing_windows: []
risk_levels: {}
"""

INVALID_KB_EMPTY_MANDATORY = """
meta:
  version: "1.0.0"
  name: "测试"

techniques: []
contraindications: []
forbidden_pairs: []
parameter_bounds: []
timing_windows: []
risk_levels: {}
"""


@pytest.fixture
def temp_valid_kb_file():
    """创建临时有效知识库文件"""
    valid_kb = """meta:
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
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".yaml",
        encoding="utf-8",
        delete=False
    ) as f:
        f.write(valid_kb)
        temp_path = f.name

    yield temp_path

    if os.path.exists(temp_path):
        os.unlink(temp_path)


def create_temp_invalid_kb(content: str):
    """创建临时无效知识库文件"""
    with tempfile.NamedTemporaryFile(
        mode="w",
        suffix=".yaml",
        encoding="utf-8",
        delete=False
    ) as f:
        f.write(content)
        temp_path = f.name
    return temp_path


class TestForbiddenPatternValidator:
    """校验器测试"""

    def test_validate_valid_kb(self, temp_valid_kb_file):
        """测试校验有效知识库"""
        validator = ForbiddenPatternValidator(temp_valid_kb_file)
        is_valid, errors = validator.validate_file()

        assert is_valid is True
        assert len(errors) == 0

    def test_validate_missing_meta(self):
        """测试校验缺少meta的知识库"""
        temp_path = create_temp_invalid_kb(INVALID_KB_MISSING_META)
        try:
            validator = ForbiddenPatternValidator(temp_path)
            is_valid, errors = validator.validate_file()

            assert is_valid is False
            assert len(errors) > 0
            assert any("meta" in e for e in errors)
        finally:
            os.unlink(temp_path)

    def test_validate_duplicate_ids(self):
        """测试校验重复ID"""
        temp_path = create_temp_invalid_kb(INVALID_KB_DUPLICATE_IDS)
        try:
            validator = ForbiddenPatternValidator(temp_path)
            is_valid, errors = validator.validate_file()

            assert is_valid is False
            assert any("重复" in e for e in errors)
        finally:
            os.unlink(temp_path)

    def test_validate_invalid_severity(self):
        """测试校验无效的severity值"""
        temp_path = create_temp_invalid_kb(INVALID_KB_BAD_SEVERITY)
        try:
            validator = ForbiddenPatternValidator(temp_path)
            is_valid, errors = validator.validate_file()

            assert is_valid is False
            assert any("severity" in e.lower() for e in errors)
        finally:
            os.unlink(temp_path)

    def test_validate_invalid_parameter_bounds(self):
        """测试校验无效的参数边界"""
        temp_path = create_temp_invalid_kb(INVALID_KB_BAD_PARAMETER_BOUNDS)
        try:
            validator = ForbiddenPatternValidator(temp_path)
            is_valid, errors = validator.validate_file()

            assert is_valid is False
            assert any("min" in e.lower() or "max" in e.lower() for e in errors)
        finally:
            os.unlink(temp_path)

    def test_validate_nonexistent_reference(self):
        """测试校验引用不存在ID"""
        temp_path = create_temp_invalid_kb(INVALID_KB_REFERENCE_NONEXISTENT)
        try:
            validator = ForbiddenPatternValidator(temp_path)
            is_valid, errors = validator.validate_file()

            assert is_valid is False
            assert any("tech_999" in e for e in errors)
        finally:
            os.unlink(temp_path)

    def test_validate_empty_mandatory_fields(self):
        """测试校验空必填字段（仅警告，不报错）"""
        temp_path = create_temp_invalid_kb(INVALID_KB_EMPTY_MANDATORY)
        try:
            validator = ForbiddenPatternValidator(temp_path)
            is_valid, errors = validator.validate_file()

            # 空列表只触发警告，不导致校验失败
            assert is_valid is True
            assert len(validator.get_warnings()) > 0
        finally:
            os.unlink(temp_path)

    def test_validate_nonexistent_file(self):
        """测试校验不存在的文件"""
        validator = ForbiddenPatternValidator("/nonexistent/path/kb.yaml")
        is_valid, errors = validator.validate_file()

        assert is_valid is False
        assert any("不存在" in e for e in errors)

    def test_validate_file_no_path(self):
        """测试未指定路径"""
        validator = ForbiddenPatternValidator()
        is_valid, errors = validator.validate_file()

        assert is_valid is False
        assert any("路径" in e for e in errors)


class TestValidationError:
    """校验错误信息测试"""

    def test_error_str(self):
        """测试错误信息字符串表示"""
        error = ValidationError("TEST_001", "测试错误", "location")
        assert "[TEST_001]" in str(error)
        assert "测试错误" in str(error)
        assert "[location]" in str(error)

    def test_error_to_dict(self):
        """测试错误信息转字典"""
        error = ValidationError("TEST_001", "测试错误", "location")
        d = error.to_dict()

        assert d["error_type"] == "TEST_001"
        assert d["message"] == "测试错误"
        assert d["location"] == "location"

    def test_error_without_location(self):
        """测试不带位置的错误"""
        error = ValidationError("TEST_001", "测试错误")
        assert "[TEST_001]" in str(error)
        assert error.location is None


class TestConvenienceFunction:
    """便捷函数测试"""

    def test_validate_knowledge_base_file_valid(self, temp_valid_kb_file):
        """测试便捷校验函数 - 有效文件"""
        is_valid, errors = validate_knowledge_base_file(temp_valid_kb_file)

        assert is_valid is True
        assert len(errors) == 0

    def test_validate_knowledge_base_file_invalid(self):
        """测试便捷校验函数 - 无效文件"""
        temp_path = create_temp_invalid_kb(INVALID_KB_MISSING_META)
        try:
            is_valid, errors = validate_knowledge_base_file(temp_path)

            assert is_valid is False
            assert len(errors) > 0
        finally:
            os.unlink(temp_path)


class TestFormatErrorsForDisplay:
    """格式化错误测试"""

    def test_format_errors_with_errors(self):
        """测试有错误时的格式化"""
        temp_path = create_temp_invalid_kb(INVALID_KB_MISSING_META)
        try:
            validator = ForbiddenPatternValidator(temp_path)
            validator.validate_file()

            formatted = validator.format_errors_for_display()
            assert "校验通过" not in formatted
            assert "错误" in formatted
        finally:
            os.unlink(temp_path)

    def test_format_errors_without_errors(self, temp_valid_kb_file):
        """测试无错误时的格式化"""
        validator = ForbiddenPatternValidator(temp_valid_kb_file)
        validator.validate_file()

        formatted = validator.format_errors_for_display()
        assert "校验通过" in formatted


class TestValidateData:
    """直接校验数据测试"""

    def test_validate_data_dict(self):
        """测试直接校验数据字典"""
        validator = ForbiddenPatternValidator()
        is_valid, errors = validator.validate_data({
            "meta": {"version": "1.0.0"},
            "techniques": [],
            "contraindications": [],
            "forbidden_pairs": [],
            "parameter_bounds": [],
            "timing_windows": [],
            "risk_levels": {}
        })

        # 空列表只触发警告，校验仍通过
        assert is_valid is True
        assert len(validator.get_warnings()) > 0

    def test_validate_data_none(self):
        """测试校验空数据"""
        validator = ForbiddenPatternValidator()
        is_valid, errors = validator.validate_data(None)

        assert is_valid is False
        assert any("空" in e for e in errors)
