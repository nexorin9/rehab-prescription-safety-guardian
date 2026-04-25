"""康复处方安全卫士 - 报告生成器集成测试

测试完整流程：知识库加载 -> NLP 抽取 -> 规则匹配 -> 风险评分 -> 报告生成

Usage:
    pytest python/tests/test_report_generator.py -v
"""

import json
import csv
import tempfile
import os
from pathlib import Path
import pytest

# 导入被测模块
import sys
sys.path.insert(0, str(Path(__file__).parent.parent.parent))

from python.src.report_generator import ReportGenerator, CheckResult
from python.src.rules_engine import RuleViolation
from python.src.risk_scorer import RiskScorer


class TestReportGenerator:
    """报告生成器测试类"""

    @pytest.fixture
    def scorer(self):
        """创建风险评分器"""
        return RiskScorer()

    @pytest.fixture
    def sample_violations(self):
        """创建测试违规数据"""
        return [
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="体外冲击波治疗",
                contraindication_id="ci_001",
                contraindication_name="骨折急性期",
                violated_rule="体外冲击波禁用于骨折急性期",
                evidence="体外冲击波治疗",
                severity="critical",
                message="【CRITICAL】体外冲击波治疗 禁用于 骨折急性期"
            ),
            RuleViolation(
                violation_type="parameter_bound",
                technique_id="tech_001",
                technique_name="体外冲击波治疗",
                parameter_name="强度",
                parameter_value="4.5",
                parameter_bound="最大4.0bar",
                violated_rule="冲击波强度不得超过4.0bar",
                evidence="强度4.5bar",
                severity="high",
                message="【参数超界】体外冲击波治疗 强度=4.5bar，超过安全上限 4.0bar"
            ),
            RuleViolation(
                violation_type="timing_window",
                technique_id="tech_002",
                technique_name="超短波透热疗法",
                contraindication_id="ci_002",
                contraindication_name="软组织损伤急性期",
                violated_rule="软组织损伤急性期禁用超短波",
                evidence="超短波治疗",
                severity="medium",
                message="【时间窗口】软组织损伤急性期禁用超短波"
            ),
        ]

    @pytest.fixture
    def high_risk_result(self, scorer, sample_violations):
        """创建高风险检查结果"""
        risk_result = scorer.score_and_explain(sample_violations)
        return CheckResult(
            prescription_id="RX20240426001",
            patient_id="P20240426001",
            prescription_text="患者左肱骨骨折急性期，行体外冲击波治疗，强度4.5bar，频率12Hz",
            violations=sample_violations,
            risk_result=risk_result,
        )

    @pytest.fixture
    def low_risk_result(self, scorer):
        """创建低风险检查结果（无违规）"""
        risk_result = scorer.score_and_explain([])
        return CheckResult(
            prescription_id="RX20240426002",
            patient_id="P20240426002",
            prescription_text="患者右膝关节僵硬，行超声波治疗，强度1.5W/cm²，时间10分钟",
            violations=[],
            risk_result=risk_result,
        )

    @pytest.fixture
    def temp_dir(self):
        """创建临时目录用于输出"""
        with tempfile.TemporaryDirectory() as tmpdir:
            yield tmpdir

    def test_check_result_to_dict(self, high_risk_result):
        """测试 CheckResult.to_dict()"""
        result_dict = high_risk_result.to_dict()

        assert result_dict["prescription_id"] == "RX20240426001"
        assert result_dict["patient_id"] == "P20240426001"
        assert result_dict["risk_score"] > 0
        assert result_dict["risk_level"] in ["极高", "高", "中", "低"]
        assert len(result_dict["violations"]) == 3

    def test_check_result_from_dict(self, high_risk_result):
        """测试 CheckResult.from_dict()"""
        original_dict = high_risk_result.to_dict()
        restored = CheckResult.from_dict(original_dict)

        assert restored.prescription_id == high_risk_result.prescription_id
        assert restored.patient_id == high_risk_result.patient_id
        assert len(restored.violations) == len(high_risk_result.violations)
        assert restored.violations[0].technique_name == "体外冲击波治疗"

    def test_generate_json_report(self, high_risk_result, low_risk_result, temp_dir):
        """测试 JSON 报告生成"""
        generator = ReportGenerator()
        output_path = os.path.join(temp_dir, "test_report.json")

        generator.generate_json_report([high_risk_result, low_risk_result], output_path)

        assert os.path.exists(output_path)

        with open(output_path, "r", encoding="utf-8") as f:
            report = json.load(f)

        assert report["report_type"] == "rehab_prescription_safety_check"
        assert report["total_prescriptions"] == 2
        assert len(report["results"]) == 2
        assert report["results"][0]["risk_level"] in ["极高", "高", "中", "低"]
        assert report["results"][1]["risk_level"] == "低"

    def test_generate_html_report(self, high_risk_result, low_risk_result, temp_dir):
        """测试 HTML 报告生成"""
        generator = ReportGenerator()
        output_path = os.path.join(temp_dir, "test_report.html")

        generator.generate_html_report([high_risk_result, low_risk_result], output_path)

        assert os.path.exists(output_path)

        with open(output_path, "r", encoding="utf-8") as f:
            html_content = f.read()

        # 验证关键元素
        assert "康复处方安全检查报告" in html_content
        assert "RX20240426001" in html_content
        assert "RX20240426002" in html_content
        assert "体外冲击波治疗" in html_content
        assert "风险等级分布" in html_content
        assert "print-btn" in html_content

    def test_generate_html_report_with_template(self, high_risk_result, temp_dir):
        """测试使用 Jinja2 模板生成 HTML 报告"""
        generator = ReportGenerator()
        output_path = os.path.join(temp_dir, "test_report_template.html")

        # 使用项目自带的模板
        template_path = Path(__file__).parent.parent.parent / "templates" / "report_template.html"
        if template_path.exists():
            generator.generate_html_report([high_risk_result], output_path, str(template_path))
            assert os.path.exists(output_path)

            with open(output_path, "r", encoding="utf-8") as f:
                html_content = f.read()

            assert "康复处方安全检查报告" in html_content

    def test_generate_csv_report(self, high_risk_result, low_risk_result, temp_dir):
        """测试 CSV 报告生成"""
        generator = ReportGenerator()
        output_path = os.path.join(temp_dir, "test_report.csv")

        generator.generate_csv_report([high_risk_result, low_risk_result], output_path)

        assert os.path.exists(output_path)

        with open(output_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            rows = list(reader)

        # 验证表头
        header = rows[0]
        assert "处方ID" in header
        assert "患者ID" in header
        assert "风险评分" in header
        assert "风险等级" in header
        assert "违规总数" in header

        # 验证数据行数（2条结果 + 1行表头）
        assert len(rows) == 3

        # 验证第一行是高风险处方
        first_data_row = rows[1]
        assert first_data_row[0] == "RX20240426001"
        assert int(first_data_row[5]) == 3  # 违规总数

        # 验证第二行是低风险处方
        second_data_row = rows[2]
        assert second_data_row[0] == "RX20240426002"
        assert int(second_data_row[5]) == 0  # 违规总数

    def test_empty_results_json(self, temp_dir):
        """测试空结果列表的 JSON 报告"""
        generator = ReportGenerator()
        output_path = os.path.join(temp_dir, "empty_report.json")

        generator.generate_json_report([], output_path)

        with open(output_path, "r", encoding="utf-8") as f:
            report = json.load(f)

        assert report["total_prescriptions"] == 0
        assert report["results"] == []

    def test_empty_results_html(self, temp_dir):
        """测试空结果列表的 HTML 报告"""
        generator = ReportGenerator()
        output_path = os.path.join(temp_dir, "empty_report.html")

        generator.generate_html_report([], output_path)

        with open(output_path, "r", encoding="utf-8") as f:
            html_content = f.read()

        assert "康复处方安全检查报告" in html_content

    def test_empty_results_csv(self, temp_dir):
        """测试空结果列表的 CSV 报告"""
        generator = ReportGenerator()
        output_path = os.path.join(temp_dir, "empty_report.csv")

        generator.generate_csv_report([], output_path)

        assert os.path.exists(output_path)

        with open(output_path, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.reader(f)
            rows = list(reader)

        # 只有表头
        assert len(rows) == 1
        assert "处方ID" in rows[0]

    def test_report_summary(self, high_risk_result, low_risk_result):
        """测试汇总信息生成"""
        generator = ReportGenerator()
        summary = generator._generate_summary([high_risk_result, low_risk_result])

        assert summary["total"] == 2
        assert summary["total_violations"] == 3
        assert "generated_at" in summary

    def test_risk_chart_data(self, high_risk_result, low_risk_result):
        """测试风险图表数据"""
        generator = ReportGenerator()
        chart_data = generator._get_risk_chart_data([high_risk_result, low_risk_result])

        assert "极高" in chart_data
        assert "高" in chart_data
        assert "中" in chart_data
        assert "低" in chart_data
        assert chart_data["高"] >= 0
        assert chart_data["低"] >= 0


class TestReportGeneratorIntegration:
    """端到端集成测试"""

    def test_full_pipeline(self):
        """测试完整流程：违规 -> 评分 -> 报告"""
        # 1. 创建违规
        violations = [
            RuleViolation(
                violation_type="forbidden_pair",
                technique_id="tech_001",
                technique_name="体外冲击波治疗",
                contraindication_id="ci_001",
                contraindication_name="骨折急性期",
                violated_rule="体外冲击波禁用于骨折急性期",
                evidence="体外冲击波治疗",
                severity="critical",
                message="【CRITICAL】体外冲击波治疗 禁用于 骨折急性期"
            ),
        ]

        # 2. 风险评分
        scorer = RiskScorer()
        risk_result = scorer.score_and_explain(violations)

        # 3. 创建检查结果
        check_result = CheckResult(
            prescription_id="INT001",
            patient_id="P001",
            prescription_text="测试处方",
            violations=violations,
            risk_result=risk_result,
        )

        # 4. 生成各种格式报告
        with tempfile.TemporaryDirectory() as tmpdir:
            generator = ReportGenerator()

            json_path = os.path.join(tmpdir, "report.json")
            html_path = os.path.join(tmpdir, "report.html")
            csv_path = os.path.join(tmpdir, "report.csv")

            generator.generate_json_report([check_result], json_path)
            generator.generate_html_report([check_result], html_path)
            generator.generate_csv_report([check_result], csv_path)

            # 5. 验证所有文件都生成了
            assert os.path.exists(json_path)
            assert os.path.exists(html_path)
            assert os.path.exists(csv_path)

            # 6. 验证 JSON 内容
            with open(json_path, "r", encoding="utf-8") as f:
                json_report = json.load(f)
            assert json_report["total_prescriptions"] == 1
            assert json_report["results"][0]["risk_score"] > 0

            # 7. 验证 CSV 内容
            with open(csv_path, "r", encoding="utf-8-sig", newline="") as f:
                csv_reader = csv.reader(f)
                rows = list(csv_reader)
            assert len(rows) == 2  # 表头 + 1条数据

            # 8. 验证 HTML 内容
            with open(html_path, "r", encoding="utf-8") as f:
                html_content = f.read()
            assert "INT001" in html_content
            assert "P001" in html_content


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
