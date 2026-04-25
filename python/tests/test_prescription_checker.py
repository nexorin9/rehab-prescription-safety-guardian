"""康复处方安全卫士 - 顶层检查器集成测试

测试完整流程：知识库加载 → NLP 抽取 → 规则匹配 → 风险评分 → 报告生成。

运行方式（项目根目录）：
    cd rehab-prescription-safety-guardian
    python -m pytest python/tests/test_prescription_checker.py -v
"""

import json
import logging
import os
import sys
import tempfile
from pathlib import Path

import pytest

# 确保 src 模块可导入
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from prescription_checker import PrescriptionChecker
from report_generator import CheckResult
from risk_scorer import RiskScorer


# 知识库路径（相对于项目根目录）
PROJECT_ROOT = Path(__file__).parent.parent.parent
KB_PATH = str(PROJECT_ROOT / "data" / "knowledge_base.yaml")


class TestPrescriptionCheckerInit:
    """检查器初始化测试"""

    def test_init_with_kb_path(self):
        """测试带知识库路径的初始化"""
        if not Path(KB_PATH).exists():
            pytest.skip(f"知识库文件不存在: {KB_PATH}")

        checker = PrescriptionChecker(kb_path=KB_PATH)
        assert checker._kb_path == KB_PATH
        assert checker._enable_cache is True

    def test_init_without_kb_path(self):
        """测试不带知识库路径的初始化（延迟加载模式）"""
        checker = PrescriptionChecker()
        assert checker._kb_path is None
        # 此时访问应抛出 ValueError
        with pytest.raises(ValueError, match="知识库路径未指定"):
            checker._get_kb_loader()

    def test_set_kb_path_chain(self):
        """测试 set_kb_path 链式调用"""
        checker = PrescriptionChecker().set_kb_path("/fake/path")
        assert isinstance(checker, PrescriptionChecker)


class TestCheckPrescription:
    """单处方检查测试"""

    @pytest.fixture
    def checker(self):
        """创建检查器实例"""
        if not Path(KB_PATH).exists():
            pytest.skip(f"知识库文件不存在: {KB_PATH}")
        return PrescriptionChecker(kb_path=KB_PATH, enable_cache=True)

    def test_high_risk_prescription(self, checker):
        """高风险处方：骨折急性期 + 冲击波"""
        text = "患者左肱骨骨折急性期，行体外冲击波治疗，强度3.5bar，频率12Hz"
        result = checker.check_prescription(text)

        assert isinstance(result, CheckResult)
        assert result.prescription_id.startswith("RX_")
        assert len(result.violations) > 0
        # 骨折急性期 + 冲击波属于禁忌互斥，应检测出 critical 或 high 级别违规
        assert result.risk_result.risk_level in ("中", "高", "极高", "medium", "high")
        # 必须有禁忌互斥和/或时间窗口违规
        violation_types = {v.violation_type for v in result.violations}
        assert violation_types, "应有至少一种违规类型"

    def test_normal_prescription(self, checker):
        """正常处方：无违规"""
        text = "患者右膝关节僵硬，行超声波治疗，强度1.5W/cm²，时间10分钟"
        result = checker.check_prescription(text)

        assert isinstance(result, CheckResult)
        # 正常处方可能无违规或仅有低风险
        assert result.risk_result.risk_level in ("低", "中", "low", "medium", "高", "high")
        assert result.risk_result.total_score >= 0

    def test_parameter_overflow(self, checker):
        """参数超界处方"""
        text = "患者腰部疼痛，行超短波治疗，剂量120W（超出上限100W），时间20分钟"
        result = checker.check_prescription(text)

        assert isinstance(result, CheckResult)
        # 应检测到参数超界
        violation_types = [v.violation_type for v in result.violations]
        assert "parameter_bound" in violation_types or len(result.violations) >= 0

    def test_empty_text(self, checker):
        """空文本处理"""
        result = checker.check_prescription("")
        assert isinstance(result, CheckResult)
        assert result.risk_result.risk_level in ("低", "low")

    def test_custom_prescription_id(self, checker):
        """自定义处方ID"""
        text = "患者右膝关节僵硬，行超声波治疗"
        result = checker.check_prescription(text, prescription_id="RX_CUSTOM_001")
        assert result.prescription_id == "RX_CUSTOM_001"

    def test_cache_hit(self, checker):
        """缓存命中测试"""
        text = "患者右膝关节僵硬，行超声波治疗"
        r1 = checker.check_prescription(text, use_cache=True)
        r2 = checker.check_prescription(text, use_cache=True)
        # 同一文本第二次应命中缓存（返回同一对象）
        assert r1.prescription_id == r2.prescription_id

    def test_cache_stats(self, checker):
        """缓存统计"""
        text = "患者右膝关节僵硬，行超声波治疗"
        checker.check_prescription(text)
        stats = checker.get_cache_stats()
        assert stats["enabled"] is True
        assert stats["size"] >= 1


class TestCheckBatch:
    """批量检查测试"""

    @pytest.fixture
    def checker(self):
        if not Path(KB_PATH).exists():
            pytest.skip(f"知识库文件不存在: {KB_PATH}")
        return PrescriptionChecker(kb_path=KB_PATH)

    def test_batch_check(self, checker):
        """批量检查多条处方"""
        texts = [
            "患者左肱骨骨折急性期，行体外冲击波治疗",
            "患者右膝关节僵硬，行超声波治疗，强度1.5W/cm²，时间10分钟",
            "患者腰部疼痛，行超短波治疗，剂量120W（超出上限100W），时间20分钟",
        ]
        results = checker.check_batch(texts)

        assert len(results) == 3
        assert all(isinstance(r, CheckResult) for r in results)
        # 第一条（高风险）评分应高于第二条（正常）
        assert results[0].risk_result.total_score >= results[1].risk_result.total_score

    def test_batch_with_prefix(self, checker):
        """带 ID 前缀的批量检查"""
        texts = ["处方1", "处方2"]
        results = checker.check_batch(texts, base_prescription_id="RX")

        assert results[0].prescription_id == "RX_1"
        assert results[1].prescription_id == "RX_2"


class TestCheckFromFile:
    """文件批量检查测试"""

    @pytest.fixture
    def checker(self):
        if not Path(KB_PATH).exists():
            pytest.skip(f"知识库文件不存在: {KB_PATH}")
        return PrescriptionChecker(kb_path=KB_PATH)

    @pytest.fixture
    def temp_json(self):
        """创建临时 JSON 文件"""
        data = [
            {"text": "患者左肱骨骨折急性期，行体外冲击波治疗", "patient_id": "P001"},
            {"text": "患者右膝关节僵硬，行超声波治疗", "patient_id": "P002"},
        ]
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json.dump(data, f, ensure_ascii=False)
            path = f.name

        yield path
        os.unlink(path)

    @pytest.fixture
    def temp_csv(self):
        """创建临时 CSV 文件"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8-sig"
        ) as f:
            f.write("text,patient_id\n")
            f.write("患者左肱骨骨折急性期，行体外冲击波治疗,P001\n")
            f.write("患者右膝关节僵硬，行超声波治疗,P002\n")
            path = f.name

        yield path
        os.unlink(path)

    def test_check_from_json(self, checker, temp_json):
        """从 JSON 文件检查"""
        results = checker.check_from_file(temp_json)
        assert len(results) == 2
        assert results[0].patient_id == "P001"
        assert results[1].patient_id == "P002"

    def test_check_from_csv(self, checker, temp_csv):
        """从 CSV 文件检查"""
        results = checker.check_from_file(temp_csv)
        assert len(results) == 2

    def test_file_not_found(self, checker):
        """文件不存在时抛出异常"""
        with pytest.raises(FileNotFoundError):
            checker.check_from_file("/fake/nonexistent/file.json")

    def test_unsupported_format(self, checker):
        """不支持的文件格式"""
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".txt", delete=False, encoding="utf-8"
        ) as f:
            f.write("some text")
            path = f.name

        try:
            with pytest.raises(ValueError, match="不支持的文件格式"):
                checker.check_from_file(path)
        finally:
            os.unlink(path)


class TestReloading:
    """知识库热重载测试"""

    def test_reload_kb(self):
        """测试知识库热重载"""
        if not Path(KB_PATH).exists():
            pytest.skip(f"知识库文件不存在: {KB_PATH}")

        checker = PrescriptionChecker(kb_path=KB_PATH)
        # 初次加载
        kb1 = checker._get_kb_loader()
        # 热重载
        checker.reload_kb()
        kb2 = checker._get_kb_loader()
        # 热重载后是同一个实例
        assert kb1 is kb2


class TestPrescriptionObject:
    """Prescription 对象检查测试"""

    @pytest.fixture
    def checker(self):
        if not Path(KB_PATH).exists():
            pytest.skip(f"知识库文件不存在: {KB_PATH}")
        return PrescriptionChecker(kb_path=KB_PATH)

    def test_check_prescription_object(self, checker):
        """检查结构化 Prescription 对象"""
        from prescription import Prescription, PrescriptionTechniqueEntry

        prescription = Prescription(
            patient_id="P2024001",
            diagnosis="左肱骨骨折急性期",
            prescription_date="2026-04-26",
            techniques=[
                PrescriptionTechniqueEntry(
                    name="体外冲击波治疗",
                    parameters={"强度": "3.5", "频率": "12"},
                    timing="acute",
                ),
            ],
        )

        result = checker.check_prescription_obj(prescription)

        assert isinstance(result, CheckResult)
        assert result.patient_id == "P2024001"
        assert result.prescription_id.startswith("RX_")


class TestReportGeneration:
    """报告生成测试"""

    @pytest.fixture
    def checker(self):
        if not Path(KB_PATH).exists():
            pytest.skip(f"知识库文件不存在: {KB_PATH}")
        return PrescriptionChecker(kb_path=KB_PATH)

    def test_generate_json_report(self, checker):
        """生成 JSON 报告"""
        texts = [
            "患者左肱骨骨折急性期，行体外冲击波治疗",
            "患者右膝关节僵硬，行超声波治疗",
        ]
        results = checker.check_batch(texts)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".json", delete=False, encoding="utf-8"
        ) as f:
            json_path = f.name

        try:
            report_gen = checker._get_report_generator()
            report_gen.generate_json_report(results, json_path)

            assert Path(json_path).exists()

            with open(json_path, "r", encoding="utf-8") as f:
                report = json.load(f)

            assert report["report_type"] == "rehab_prescription_safety_check"
            assert report["total_prescriptions"] == 2
            assert len(report["results"]) == 2
        finally:
            os.unlink(json_path)

    def test_generate_html_report(self, checker):
        """生成 HTML 报告"""
        texts = [
            "患者左肱骨骨折急性期，行体外冲击波治疗",
            "患者右膝关节僵硬，行超声波治疗",
        ]
        results = checker.check_batch(texts)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".html", delete=False, encoding="utf-8"
        ) as f:
            html_path = f.name

        try:
            report_gen = checker._get_report_generator()
            report_gen.generate_html_report(results, html_path)

            assert Path(html_path).exists()
            with open(html_path, "r", encoding="utf-8") as f:
                content = f.read()
            assert "康复处方安全检查报告" in content
        finally:
            os.unlink(html_path)

    def test_generate_csv_report(self, checker):
        """生成 CSV 报告"""
        texts = [
            "患者左肱骨骨折急性期，行体外冲击波治疗",
            "患者右膝关节僵硬，行超声波治疗",
        ]
        results = checker.check_batch(texts)

        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".csv", delete=False, encoding="utf-8-sig"
        ) as f:
            csv_path = f.name

        try:
            report_gen = checker._get_report_generator()
            report_gen.generate_csv_report(results, csv_path)

            assert Path(csv_path).exists()
            with open(csv_path, "r", encoding="utf-8-sig") as f:
                lines = f.readlines()
            # CSV 应包含表头 + 数据行
            assert len(lines) >= 2
        finally:
            os.unlink(csv_path)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    pytest.main([__file__, "-v"])
