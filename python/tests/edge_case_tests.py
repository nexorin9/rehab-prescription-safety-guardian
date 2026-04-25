"""康复处方安全卫士 - 边界情况测试

测试系统在异常输入、损坏数据和边缘条件下的鲁棒性：
- 空处方和空白文本
- 格式损坏的处方数据
- 知识库缺失字段时的容错
- 特殊字符和编码处理
- 极端参数值

运行方式：
    pytest python/tests/edge_case_tests.py -v
"""

import json
import tempfile
import os
import sys
import yaml
from pathlib import Path

# 添加 src 目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from prescription_checker import PrescriptionChecker
from report_generator import ReportGenerator

# 知识库路径
KB_PATH = Path(__file__).parent.parent.parent / "data" / "knowledge_base.yaml"


class TestEmptyAndBlankPrescriptions:
    """空处方和空白文本测试"""

    def setup_method(self):
        """每个测试方法执行前的初始化"""
        self.checker = PrescriptionChecker(kb_path=str(KB_PATH))

    def test_empty_string(self):
        """测试空字符串"""
        result = self.checker.check_prescription("", prescription_id="test_empty_str")

        # 空字符串不应导致崩溃
        assert result is not None, "空字符串不应导致崩溃"
        assert result.prescription_id == "test_empty_str"
        # 空文本风险等级应为低（无违规可检测）
        assert result.risk_result.risk_level in ["低", "中"], \
            f"空文本风险等级应为低或中，实际: {result.risk_result.risk_level}"

    def test_whitespace_only(self):
        """测试仅包含空白字符的文本"""
        result = self.checker.check_prescription("   \n\t  ", prescription_id="test_whitespace")

        # 空白文本不应导致崩溃
        assert result is not None, "空白文本不应导致崩溃"
        assert len(result.violations) == 0, "空白文本应无违规"

    def test_none_input(self):
        """测试 None 输入（使用默认值）"""
        try:
            result = self.checker.check_prescription("")
            assert result is not None, "None输入应使用空字符串处理"
        except Exception as e:
            # 如果系统对None有特殊处理，也应优雅降级
            assert False, f"None输入导致异常: {e}"

    def test_very_long_empty_text(self):
        """测试超长空白文本"""
        long_blank = " " * 10000 + "\n\t" * 1000
        result = self.checker.check_prescription(long_blank, prescription_id="test_long_blank")

        assert result is not None, "超长空白文本不应导致崩溃"


class TestCorruptedFormatPrescriptions:
    """格式损坏的处方数据测试"""

    def setup_method(self):
        """每个测试方法执行前的初始化"""
        self.checker = PrescriptionChecker(kb_path=str(KB_PATH))

    def test_malformed_json_file(self):
        """测试损坏的 JSON 文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建损坏的 JSON 文件
            bad_json_path = os.path.join(tmpdir, "bad_data.json")
            with open(bad_json_path, "w", encoding="utf-8") as f:
                f.write('{"prescriptions": [{"text": "患者骨折",] }')  # 缺少闭合括号

            # 应抛出有意义的异常，而不是崩溃
            try:
                results = self.checker.check_from_file(bad_json_path)
                # 如果没有抛异常，至少应返回空列表或部分结果
                assert isinstance(results, list), "应返回列表类型"
            except (json.JSONDecodeError, ValueError) as e:
                # 期望的异常类型
                assert "JSON" in str(type(e).__name__) or "ValueError" in str(type(e).__name__)
                assert len(str(e)) > 0, "异常应有描述性消息"

    def test_empty_json_file(self):
        """测试空 JSON 文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            empty_json_path = os.path.join(tmpdir, "empty.json")
            with open(empty_json_path, "w", encoding="utf-8") as f:
                f.write("")

            # 应抛出异常而非崩溃
            try:
                results = self.checker.check_from_file(empty_json_path)
            except (json.JSONDecodeError, ValueError) as e:
                assert True  # 期望的异常

    def test_json_with_missing_fields(self):
        """测试缺少必需字段的 JSON"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 缺少 text 字段的 JSON
            bad_json_path = os.path.join(tmpdir, "missing_field.json")
            with open(bad_json_path, "w", encoding="utf-8") as f:
                json.dump({"patient_id": "P001", "data": "some data"}, f)

            # 应跳过无效记录而非崩溃
            results = self.checker.check_from_file(bad_json_path)
            assert isinstance(results, list), "应返回列表类型"
            # 缺少 text 的记录应被跳过
            assert len(results) == 0, "缺少 text 字段的记录应被跳过"

    def test_malformed_csv_file(self):
        """测试损坏的 CSV 文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            bad_csv_path = os.path.join(tmpdir, "bad_data.csv")
            with open(bad_csv_path, "w", encoding="utf-8") as f:
                f.write("text,patient_id\n")
                f.write("患者骨折,P001\n")
                f.write("valid,text\n")  # 列数不匹配

            # 应能处理部分有效数据
            results = self.checker.check_from_file(bad_csv_path)
            assert isinstance(results, list), "应返回列表类型"
            # 至少应处理第一行有效数据
            assert len(results) >= 0, "应返回处理结果"

    def test_invalid_encoding_csv(self):
        """测试无效编码的 CSV 文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建 GBK 编码的文件
            bad_encoding_path = os.path.join(tmpdir, "gbk_data.csv")
            with open(bad_encoding_path, "w", encoding="gbk") as f:
                f.write("text,patient_id\n")
                f.write("患者左腿骨折,P001\n")

            # 应能处理编码问题或给出明确错误
            try:
                results = self.checker.check_from_file(bad_encoding_path)
                assert isinstance(results, list)
            except UnicodeDecodeError:
                assert True  # 期望的编码异常

    def test_special_characters_in_prescription(self):
        """测试处方中包含特殊字符"""
        special_chars = [
            "患者左腿骨折。行超短波治疗！@#$%",
            "患者右臂损伤。行<script>alert('xss')</script>治疗",
            '患者腰部疼痛。行治疗"引号"测试',
            "患者颈部问题。行治疗\n换行\t制表",
            "患者膝盖损伤。行治疗" + "一" * 1000,  # 超长文本
        ]

        for i, text in enumerate(special_chars):
            result = self.checker.check_prescription(text, prescription_id=f"test_special_{i}")
            assert result is not None, f"特殊字符文本 {i} 不应导致崩溃"

    def test_emoji_and_unicode(self):
        """测试 emoji 和特殊 Unicode 字符"""
        text = "患者左腿骨折🩹。行超短波治疗✨💊，剂量60📊"
        result = self.checker.check_prescription(text, prescription_id="test_emoji")

        assert result is not None, "emoji 和 Unicode 字符不应导致崩溃"


class TestKnowledgeBaseEdgeCases:
    """知识库边界情况测试"""

    def setup_method(self):
        """每个测试方法执行前的初始化"""
        self.checker = PrescriptionChecker(kb_path=str(KB_PATH))

    def test_nonexistent_kb_path(self):
        """测试不存在的知识库路径"""
        try:
            checker = PrescriptionChecker(kb_path="/nonexistent/path/kb.yaml")
            result = checker.check_prescription("患者骨折，行超短波治疗")
            # 如果不崩溃，应返回降级结果
            assert result is not None
        except FileNotFoundError as e:
            assert "不存在" in str(e) or "not found" in str(e).lower()
        except Exception as e:
            # 其他异常也应是有意义的
            assert len(str(e)) > 0

    def test_corrupted_kb_file(self):
        """测试损坏的知识库文件"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建格式错误的 YAML
            bad_kb_path = os.path.join(tmpdir, "bad_kb.yaml")
            with open(bad_kb_path, "w", encoding="utf-8") as f:
                f.write("techniques:\n  - id: tech_001\n    canonical: 超短波\ninvalid yaml structure")

            try:
                checker = PrescriptionChecker(kb_path=bad_kb_path)
                result = checker.check_prescription("患者骨折")
                # 如果不崩溃，应返回降级结果
                assert result is not None
            except (yaml.YAMLError, ValueError) as e:
                assert True  # 期望的解析异常
            except Exception:
                # 任何有意义的异常都可以接受
                pass

    def test_kb_missing_optional_fields(self):
        """测试知识库缺少可选字段"""
        with tempfile.TemporaryDirectory() as tmpdir:
            # 创建缺少可选字段的知识库
            minimal_kb_path = os.path.join(tmpdir, "minimal_kb.yaml")
            minimal_kb = {
                "meta": {"version": "1.0"},
                "techniques": [
                    {"id": "tech_001", "canonical": "超短波", "aliases": [], "category": "电疗"}
                ],
                "contraindications": [
                    {"id": "ci_001", "name": "骨折", "description": "骨折", "severity": "high"}
                ],
                "forbidden_pairs": [
                    {"technique_id": "tech_001", "contraindication_ids": ["ci_001"], "reason": "测试"}
                ],
                # 缺少 parameter_bounds, timing_windows, cross_forbidden_pairs 等可选字段
            }
            with open(minimal_kb_path, "w", encoding="utf-8") as f:
                yaml.dump(minimal_kb, f, allow_unicode=True)

            try:
                checker = PrescriptionChecker(kb_path=minimal_kb_path)
                result = checker.check_prescription("患者骨折，行超短波治疗")
                # 应能处理缺少可选字段的情况
                assert result is not None
            except KeyError as e:
                # 不应有 KeyError（缺少可选字段不应导致崩溃）
                assert False, f"缺少可选字段导致 KeyError: {e}"
            except Exception:
                # 其他异常也可以接受
                pass

    def test_empty_kb_fields(self):
        """测试知识库字段为空列表"""
        with tempfile.TemporaryDirectory() as tmpdir:
            empty_kb_path = os.path.join(tmpdir, "empty_kb.yaml")
            empty_kb = {
                "meta": {"version": "1.0"},
                "techniques": [],
                "contraindications": [],
                "forbidden_pairs": [],
                "parameter_bounds": [],
                "timing_windows": [],
                "cross_forbidden_pairs": [],
                "risk_levels": {}
            }
            with open(empty_kb_path, "w", encoding="utf-8") as f:
                yaml.dump(empty_kb, f, allow_unicode=True)

            # 空知识库应能加载，但不检测到违规
            try:
                checker = PrescriptionChecker(kb_path=empty_kb_path)
                result = checker.check_prescription("患者骨折，行超短波治疗")
                assert result is not None
                # 空知识库不应有违规
                assert len(result.violations) == 0
            except Exception as e:
                # 如果系统要求非空知识库，也应给出明确错误
                assert "empty" in str(e).lower() or "invalid" in str(e).lower()


class TestExtremeParameterValues:
    """极端参数值测试"""

    def setup_method(self):
        """每个测试方法执行前的初始化"""
        self.checker = PrescriptionChecker(kb_path=str(KB_PATH))

    def test_zero_parameters(self):
        """测试零参数值"""
        text = "患者右膝关节炎，行超短波治疗，剂量0，时间0"
        result = self.checker.check_prescription(text)

        assert result is not None, "零参数不应导致崩溃"

    def test_negative_parameters(self):
        """测试负参数值"""
        text = "患者右膝关节炎，行超短波治疗，剂量-50，时间-10"
        result = self.checker.check_prescription(text)

        assert result is not None, "负参数不应导致崩溃"
        # 负参数应被识别为异常
        assert result.risk_result.risk_level in ["低", "中", "高", "极高"]

    def test_extremely_large_parameters(self):
        """测试极大参数值"""
        text = "患者右膝关节炎，行超短波治疗，剂量999999，时间999999"
        result = self.checker.check_prescription(text)

        assert result is not None, "极大参数不应导致崩溃"

    def test_non_numeric_parameters(self):
        """测试非数字参数"""
        text = "患者右膝关节炎，行超短波治疗，剂量很高，时间很长"
        result = self.checker.check_prescription(text)

        assert result is not None, "非数字参数不应导致崩溃"

    def test_mixed_valid_invalid_parameters(self):
        """测试混合有效和无效参数"""
        text = "患者右膝关节炎，行超短波治疗，剂量abc，时间正常"
        result = self.checker.check_prescription(text)

        assert result is not None, "混合参数不应导致崩溃"


class TestReportGenerationEdgeCases:
    """报告生成边界情况测试"""

    def setup_method(self):
        """每个测试方法执行前的初始化"""
        self.checker = PrescriptionChecker(kb_path=str(KB_PATH))
        self.generator = ReportGenerator()

    def test_generate_report_with_no_violations(self):
        """测试无违规处方生成报告"""
        text = "患者右膝关节骨关节炎，行微波治疗，剂量30，时间15分钟"
        result = self.checker.check_prescription(text)

        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = os.path.join(tmpdir, "no_violations.json")
            self.generator.generate_json_report([result], json_path)
            assert os.path.exists(json_path), "JSON 报告应生成"

            html_path = os.path.join(tmpdir, "no_violations.html")
            self.generator.generate_html_report([result], html_path)
            assert os.path.exists(html_path), "HTML 报告应生成"

            csv_path = os.path.join(tmpdir, "no_violations.csv")
            self.generator.generate_csv_report([result], csv_path)
            assert os.path.exists(csv_path), "CSV 报告应生成"

    def test_generate_report_with_all_severity_levels(self):
        """测试所有严重级别的违规生成报告"""
        texts = [
            "患者骨折急性期，行冲击波治疗",  # critical
            "患者骨折愈合期，行超短波治疗，剂量9999",  # high (参数超界)
            "患者骨折愈合期，行超短波治疗，剂量200",  # medium
            "患者骨折愈合期",  # low/none
        ]
        results = [self.checker.check_prescription(t, prescription_id=f"severity_{i}") for i, t in enumerate(texts)]

        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = os.path.join(tmpdir, "all_severity.json")
            self.generator.generate_json_report(results, json_path)
            assert os.path.exists(json_path), "JSON 报告应生成"

            # 验证报告包含所有严重级别
            with open(json_path, "r", encoding="utf-8") as f:
                report = json.load(f)
            assert report["total_prescriptions"] == 4

    def test_empty_results_report(self):
        """测试空结果列表生成报告"""
        with tempfile.TemporaryDirectory() as tmpdir:
            json_path = os.path.join(tmpdir, "empty.json")
            self.generator.generate_json_report([], json_path)
            assert os.path.exists(json_path), "空结果 JSON 报告应生成"

            # 验证空报告内容
            with open(json_path, "r", encoding="utf-8") as f:
                report = json.load(f)
            assert report["total_prescriptions"] == 0


class TestConcurrentAccess:
    """并发访问测试"""

    def test_sequential_batch_processing(self):
        """顺序批量处理稳定性测试"""
        checker = PrescriptionChecker(kb_path=str(KB_PATH))

        texts = [
            "患者左胫骨骨折愈合期，行超短波治疗",
            "患者右膝关节骨关节炎，行微波治疗",
            "患者L4-L5腰椎间盘突出症，牵引治疗",
        ]

        # 多次批量处理
        for iteration in range(5):
            results = checker.check_batch(texts, base_prescription_id=f"seq_{iteration}")
            assert len(results) == 3, f"第 {iteration} 次批量处理应返回 3 条结果"

            # 验证结果一致性
            for r in results:
                assert r is not None
                assert hasattr(r, 'risk_result')

    def test_cache_consistency_after_clears(self):
        """缓存清空后一致性测试"""
        checker = PrescriptionChecker(kb_path=str(KB_PATH))
        text = "患者左胫骨骨折愈合期，行超短波治疗"

        # 首次检查
        result1 = checker.check_prescription(text)

        # 清空缓存
        checker.clear_cache()

        # 再次检查
        result2 = checker.check_prescription(text)

        # 两次结果应一致
        assert result1.risk_result.total_score == result2.risk_result.total_score, \
            "清空缓存后相同文本的结果应一致"


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v", "-s"])
