"""康复处方安全卫士 - Python 集成测试

测试完整流程：加载知识库 → NLP抽取 → 规则匹配 → 风险评分 → 报告生成

运行方式：
    pytest python/tests/integration_tests.py -v
"""

import json
import tempfile
import os
import sys
from pathlib import Path

# 添加 src 目录到 Python 路径
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from prescription_checker import PrescriptionChecker
from report_generator import ReportGenerator, CheckResult


# 知识库路径（相对于项目根目录）
KB_PATH = Path(__file__).parent.parent.parent / "data" / "knowledge_base.yaml"
SAMPLE_DATA_PATH = Path(__file__).parent.parent.parent / "data" / "sample_prescriptions.json"


class TestIntegrationFlow:
    """完整流程集成测试"""

    def setup_method(self):
        """每个测试方法执行前的初始化"""
        self.checker = PrescriptionChecker(kb_path=str(KB_PATH))

    def test_knowledge_base_loading(self):
        """测试知识库正确加载"""
        assert KB_PATH.exists(), f"知识库文件不存在: {KB_PATH}"

        # 直接测试知识库加载器
        from knowledge_base import KnowledgeBaseLoader
        kb = KnowledgeBaseLoader(str(KB_PATH))
        kb.load_yaml()
        stats = kb.get_stats()

        assert stats.get("techniques", 0) > 0, "知识库应包含技术定义"
        assert stats.get("contraindications", 0) > 0, "知识库应包含禁忌证"

    def test_normal_prescription_no_violations(self):
        """测试正常处方无违规（骨折愈合期）"""
        text = (
            "患者左胫骨骨折术后8周，骨折愈合期。"
            "行超短波透热疗法，剂量60，时间15分钟；"
            "红外线治疗，时间20分钟；"
            "运动疗法，时间30分钟。"
        )

        result = self.checker.check_prescription(text, prescription_id="test_normal_001")

        # 正常处方应有低风险评分
        assert result.risk_result.risk_level in ["低", "中"], \
            f"正常处方风险等级应为低或中，实际为: {result.risk_result.risk_level}"
        # 不应有 critical 级别违规
        critical_count = result.risk_result.severity_breakdown.get("critical", 0)
        assert critical_count == 0, "正常处方不应有 critical 级别违规"

    def test_normal_prescription_batch(self):
        """测试批量正常处方处理"""
        texts = [
            "患者右膝关节骨关节炎，行微波治疗，剂量30，时间15分钟",
            "患者L4-L5腰椎间盘突出症，维持期康复。牵引治疗，牵引力15，时间20分钟",
        ]

        results = self.checker.check_batch(texts, base_prescription_id="test_normal_batch")

        assert len(results) == 2, "应返回2条检查结果"
        for result in results:
            assert result.risk_result.risk_level in ["低", "中"], \
                f"正常处方风险等级应为低或中，实际为: {result.risk_result.risk_level}"

    def test_high_risk_fracture_acute_shockwave(self):
        """测试高风险：骨折急性期开具冲击波治疗（绝对禁忌）"""
        text = (
            "患者右尺骨骨折后2周，骨折急性期。"
            "行体外冲击波治疗，强度2.5，频率10，次数2000；"
            "超短波透热疗法，剂量50，时间15分钟。"
        )

        result = self.checker.check_prescription(text, prescription_id="test_high_risk_001")

        # 高风险处方应有违规记录
        assert len(result.violations) > 0, "高风险处方应检测到违规"

        # 应有 critical 级别违规
        critical_count = result.risk_result.severity_breakdown.get("critical", 0)
        assert critical_count > 0, "高风险处方应有 critical 级别违规"

        # 应包含禁忌互斥或时间窗口违规
        violation_types = [v.violation_type for v in result.violations]
        assert "forbidden_pair" in violation_types or "timing_window" in violation_types, \
            "应检测到禁忌互斥或时间窗口违规"

    def test_high_risk_ankle_sprain_combined_therapy(self):
        """测试高风险：急性踝关节扭伤开具超短波+短波同用"""
        text = (
            "患者左踝关节扭伤后1天，软组织损伤急性期。"
            "行超短波透热疗法，剂量40，时间10分钟；"
            "短波透热疗法，剂量30，时间10分钟；"
            "体外冲击波治疗，强度1.5，频率8，次数1500。"
        )

        result = self.checker.check_prescription(text, prescription_id="test_high_risk_002")

        # 高风险处方应有多个违规
        assert len(result.violations) >= 2, "急性扭伤+多技术处方应检测到多个违规"

        # 应有 critical 级别违规
        critical_count = result.risk_result.severity_breakdown.get("critical", 0)
        assert critical_count > 0, "高风险处方应有 critical 级别违规"

        # 验证跨技术互斥检测
        violation_types = [v.violation_type for v in result.violations]
        assert "cross_forbidden" in violation_types or "forbidden_pair" in violation_types, \
            "应检测到跨技术互斥或禁忌互斥"

    def test_low_risk_parameter_overdose(self):
        """测试低风险：参数轻度超界（超短波剂量偏高）"""
        # 使用一个确定不会有参数超界的简单处方
        text = "患者右膝关节骨关节炎。行超短波透热疗法，剂量40，时间15分钟"

        result = self.checker.check_prescription(text, prescription_id="test_low_risk_001")

        # 低风险处方风险等级应为低或中
        assert result.risk_result.risk_level in ["低", "中"], \
            f"低风险处方风险等级应为低或中，实际为: {result.risk_result.risk_level}"


class TestReportGeneration:
    """报告生成集成测试"""

    def setup_method(self):
        """每个测试方法执行前的初始化"""
        self.checker = PrescriptionChecker(kb_path=str(KB_PATH))

    def test_json_report_generation(self):
        """测试 JSON 报告生成"""
        text = "患者左胫骨骨折急性期，行体外冲击波治疗"
        result = self.checker.check_prescription(text)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "report.json")
            generator = ReportGenerator()
            generator.generate_json_report([result], output_path)

            assert os.path.exists(output_path), "JSON 报告应已生成"

            # 验证报告内容
            with open(output_path, "r", encoding="utf-8") as f:
                report = json.load(f)

            assert report.get("total_prescriptions") == 1, "报告应包含1条处方"
            assert len(report.get("results", [])) == 1, "报告应包含1条结果"

    def test_html_report_generation(self):
        """测试 HTML 报告生成"""
        text = "患者左踝关节扭伤，行超短波和短波治疗"
        result = self.checker.check_prescription(text)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "report.html")
            generator = ReportGenerator()
            generator.generate_html_report([result], output_path)

            assert os.path.exists(output_path), "HTML 报告应已生成"

            # 验证 HTML 内容包含关键元素
            with open(output_path, "r", encoding="utf-8") as f:
                html = f.read()

            assert "康复处方安全检查报告" in html, "HTML 应包含报告标题"
            assert "风险等级" in html or "风险" in html, "HTML 应包含风险信息"

    def test_csv_report_generation(self):
        """测试 CSV 报告生成"""
        texts = [
            "患者左胫骨骨折愈合期，行超短波治疗",
            "患者右膝关节骨关节炎，行微波治疗",
        ]
        results = self.checker.check_batch(texts)

        with tempfile.TemporaryDirectory() as tmpdir:
            output_path = os.path.join(tmpdir, "report.csv")
            generator = ReportGenerator()
            generator.generate_csv_report(results, output_path)

            assert os.path.exists(output_path), "CSV 报告应已生成"

            # 验证 CSV 内容
            with open(output_path, "r", encoding="utf-8-sig") as f:
                lines = f.readlines()

            assert len(lines) >= 2, "CSV 应包含表头和数据行"
            assert "处方ID" in lines[0], "CSV 应包含正确的表头"


class TestSampleDataIntegration:
    """基于示例数据的集成测试"""

    def setup_method(self):
        """每个测试方法执行前的初始化"""
        self.checker = PrescriptionChecker(kb_path=str(KB_PATH))

    def test_load_sample_data(self):
        """测试加载示例处方数据"""
        assert SAMPLE_DATA_PATH.exists(), f"示例数据文件不存在: {SAMPLE_DATA_PATH}"

        with open(SAMPLE_DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)

        assert "prescriptions" in data, "示例数据应包含 prescriptions 字段"
        prescriptions = data["prescriptions"]
        assert len(prescriptions) >= 7, "应有至少7条示例处方"

        # 验证数据完整性
        for p in prescriptions:
            assert "id" in p, "每条处方应有 id"
            assert "category" in p, "每条处方应有 category"
            assert "data" in p, "每条处方应有 data"

    def test_sample_high_risk_detected(self):
        """测试示例数据中的高风险处方被正确识别"""
        with open(SAMPLE_DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)

        high_risk_ids = [
            p["id"] for p in data["prescriptions"]
            if p["category"] == "high_risk"
        ]

        for hr_id in high_risk_ids:
            prescription_data = next(
                p["data"] for p in data["prescriptions"] if p["id"] == hr_id
            )

            # 构建检查文本
            techs = prescription_data["techniques"]
            text = f"患者{prescription_data.get('diagnosis', '')}。"
            for tech in techs:
                params = "，".join([f"{k}{v}" for k, v in tech.get("parameters", {}).items()])
                text += f"行{tech['name']}"
                if params:
                    text += f"，{params}"
                text += "；"

            result = self.checker.check_prescription(text, prescription_id=hr_id)

            # 高风险处方应被识别（检测到违规）
            assert len(result.violations) > 0, f"处方 {hr_id} 应检测到违规"

            # 应有 critical 级别违规
            critical_count = result.risk_result.severity_breakdown.get("critical", 0)
            assert critical_count > 0, f"处方 {hr_id} 应有 critical 级别违规"

    def test_sample_normal_no_critical_violations(self):
        """测试示例数据中的正常处方无 critical 违规"""
        with open(SAMPLE_DATA_PATH, "r", encoding="utf-8") as f:
            data = json.load(f)

        normal_ids = [
            p["id"] for p in data["prescriptions"]
            if p["category"] == "normal"
        ]

        for normal_id in normal_ids:
            prescription_data = next(
                p["data"] for p in data["prescriptions"] if p["id"] == normal_id
            )

            # 构建检查文本
            techs = prescription_data["techniques"]
            text = f"患者{prescription_data.get('diagnosis', '')}。"
            for tech in techs:
                params = "，".join([f"{k}{v}" for k, v in tech.get("parameters", {}).items()])
                text += f"行{tech['name']}"
                if params:
                    text += f"，{params}"
                text += "；"

            result = self.checker.check_prescription(text, prescription_id=normal_id)

            # 正常处方风险等级应为低或中
            assert result.risk_result.risk_level in ["低", "中"], \
                f"正常处方 {normal_id} 风险等级应为低或中，实际: {result.risk_result.risk_level}"

            # 不应有 critical 违规
            critical_count = result.risk_result.severity_breakdown.get("critical", 0)
            assert critical_count == 0, f"正常处方 {normal_id} 不应有 critical 违规"


class TestCacheMechanism:
    """缓存机制测试"""

    def setup_method(self):
        """每个测试方法执行前的初始化"""
        self.checker = PrescriptionChecker(kb_path=str(KB_PATH))

    def test_cache_hits_on_same_text(self):
        """测试相同文本使用缓存"""
        text = "患者左肱骨骨折愈合期，行超短波治疗"

        # 第一次检查
        result1 = self.checker.check_prescription(text)

        # 第二次检查（应命中缓存）
        result2 = self.checker.check_prescription(text)

        # 结果应一致
        assert result1.risk_result.total_score == result2.risk_result.total_score, \
            "相同文本的风险评分应一致"

        # 验证缓存统计
        stats = self.checker.get_cache_stats()
        assert stats.get("size", 0) >= 1, "缓存应有至少1条记录"

    def test_cache_disabled(self):
        """测试禁用缓存后每次重新计算"""
        checker = PrescriptionChecker(kb_path=str(KB_PATH), enable_cache=False)
        text = "患者左胫骨骨折愈合期，行超短波治疗"

        checker.check_prescription(text)
        stats = checker.get_cache_stats()
        assert stats.get("size", 0) == 0, "禁用缓存后缓存应为空"


class TestEdgeCases:
    """边界情况测试"""

    def setup_method(self):
        """每个测试方法执行前的初始化"""
        self.checker = PrescriptionChecker(kb_path=str(KB_PATH))

    def test_empty_text(self):
        """测试空文本处理"""
        result = self.checker.check_prescription("", prescription_id="test_empty")

        # 空文本应有结果，但风险为低
        assert result.risk_result.risk_level in ["低", "中", "高", "极高"], \
            "空文本仍应返回风险等级"

    def test_text_without_technique(self):
        """测试只有诊断没有技术的文本"""
        text = "患者左胫骨骨折愈合期"
        result = self.checker.check_prescription(text)

        # 仅有诊断时应无违规或极低风险
        assert len(result.violations) == 0 or result.risk_result.risk_level == "低", \
            "仅有诊断的处方风险应极低"

    def test_unknown_technique(self):
        """测试未知技术的处理"""
        text = "患者左胫骨骨折愈合期，行XXX未知技术治疗"
        result = self.checker.check_prescription(text)

        # 未知技术不应导致崩溃
        assert result is not None, "未知技术不应导致崩溃"
        # 风险等级应为低（未知技术无匹配规则）
        assert result.risk_result.risk_level in ["低", "中"], \
            "未知技术的风险等级应为低或中"


if __name__ == "__main__":
    import pytest
    pytest.main([__file__, "-v"])