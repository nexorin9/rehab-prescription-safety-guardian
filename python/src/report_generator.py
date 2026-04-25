"""康复处方安全卫士 - 多格式报告生成器

支持生成 JSON、HTML、CSV 三种格式的检查报告：
- JSON：结构化数据，便于程序二次处理
- HTML：可视化报表，带风险色块、违规列表、整改清单
- CSV：表格格式，便于信息科二次分析

Usage:
    generator = ReportGenerator()
    generator.generate_json_report(results, "output.json")
    generator.generate_html_report(results, "output.html")
    generator.generate_csv_report(results, "output.csv")
"""

import csv
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional

try:
    from .rules_engine import RuleViolation
    from .risk_scorer import RiskScorer, RiskScoreResult
except ImportError:
    from rules_engine import RuleViolation
    from risk_scorer import RiskScorer, RiskScoreResult

logger = logging.getLogger(__name__)


class CheckResult:
    """单条处方检查结果

    封装一次处方检查的完整输出，作为报告生成器的输入格式。
    """

    def __init__(
        self,
        prescription_id: str,
        patient_id: str,
        prescription_text: str,
        violations: List[RuleViolation],
        risk_result: RiskScoreResult,
        check_time: Optional[str] = None,
        metadata: Optional[Dict[str, Any]] = None
    ):
        self.prescription_id = prescription_id
        self.patient_id = patient_id
        self.prescription_text = prescription_text
        self.violations = violations
        self.risk_result = risk_result
        self.check_time = check_time or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.metadata = metadata or {}

    def to_dict(self) -> Dict[str, Any]:
        """转换为字典格式"""
        return {
            "prescription_id": self.prescription_id,
            "patient_id": self.patient_id,
            "prescription_text": self.prescription_text,
            "check_time": self.check_time,
            "violations": [v.to_dict() for v in self.violations],
            "risk_score": self.risk_result.total_score,
            "risk_level": self.risk_result.risk_level,
            "risk_color": self.risk_result.risk_color if hasattr(self.risk_result, 'risk_color') else "",
            "severity_breakdown": self.risk_result.severity_breakdown,
            "type_breakdown": self.risk_result.type_breakdown,
            "recommendation": self.risk_result.recommendation,
            "explanation": self.risk_result.explanation,
            "metadata": self.metadata,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "CheckResult":
        """从字典创建检查结果"""
        try:
            from .rules_engine import RuleViolation
            from .risk_scorer import RiskScoreResult
        except ImportError:
            from rules_engine import RuleViolation
            from risk_scorer import RiskScoreResult

        violations = [RuleViolation(**v) for v in data.get("violations", [])]

        risk_result = RiskScoreResult(
            total_score=data.get("risk_score", 0.0),
            risk_level=data.get("risk_level", "低"),
            severity_breakdown=data.get("severity_breakdown", {}),
            type_breakdown=data.get("type_breakdown", {}),
            recommendation=data.get("recommendation", ""),
            explanation=data.get("explanation", ""),
        )

        return cls(
            prescription_id=data.get("prescription_id", ""),
            patient_id=data.get("patient_id", ""),
            prescription_text=data.get("prescription_text", ""),
            violations=violations,
            risk_result=risk_result,
            check_time=data.get("check_time"),
            metadata=data.get("metadata", {}),
        )


class ReportGenerator:
    """多格式报告生成器

    生成 JSON、HTML、CSV 三种格式的检查报告。
    """

    def __init__(self, template_dir: Optional[str] = None):
        """初始化报告生成器

        Args:
            template_dir: HTML 模板目录路径
        """
        self.template_dir = template_dir
        self.scorer = RiskScorer()

    def generate_json_report(
        self,
        results: List[CheckResult],
        output_path: str
    ) -> None:
        """生成 JSON 格式报告

        Args:
            results: 检查结果列表
            output_path: 输出文件路径
        """
        report = {
            "report_type": "rehab_prescription_safety_check",
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "total_prescriptions": len(results),
            "summary": self._generate_summary(results),
            "results": [r.to_dict() for r in results],
        }

        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=2)

        logger.info(f"JSON 报告已生成: {output_path}")

    def generate_html_report(
        self,
        results: List[CheckResult],
        output_path: str,
        template_path: Optional[str] = None
    ) -> None:
        """生成 HTML 可视化报表

        Args:
            results: 检查结果列表
            output_path: 输出文件路径
            template_path: HTML 模板路径（若为 None 则使用内置模板）
        """
        if template_path and Path(template_path).exists():
            self._generate_html_from_template(results, output_path, template_path)
        else:
            self._generate_html_standalone(results, output_path)

        logger.info(f"HTML 报告已生成: {output_path}")

    def _generate_html_from_template(
        self,
        results: List[CheckResult],
        output_path: str,
        template_path: str
    ) -> None:
        """使用 Jinja2 模板生成 HTML 报告"""
        try:
            from jinja2 import Template
        except ImportError:
            logger.warning("Jinja2 未安装，使用独立 HTML 生成")
            self._generate_html_standalone(results, output_path)
            return

        with open(template_path, "r", encoding="utf-8") as f:
            template_content = f.read()

        template = Template(template_content)
        html_content = template.render(
            results=results,
            summary=self._generate_summary(results),
            generated_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            risk_color_map=self._get_risk_color_map(),
        )

        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w", encoding="utf-8") as f:
            f.write(html_content)

    def _generate_html_standalone(
        self,
        results: List[CheckResult],
        output_path: str
    ) -> None:
        """生成独立的 HTML 报告（不依赖外部模板文件）"""
        html_content = self._build_html_content(results)

        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w", encoding="utf-8") as f:
            f.write(html_content)

    def _build_html_content(self, results: List[CheckResult]) -> str:
        """构建完整的 HTML 内容"""
        summary = self._generate_summary(results)
        risk_chart_data = self._get_risk_chart_data(results)

        html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>康复处方安全检查报告</title>
    <style>
        * {{ margin: 0; padding: 0; box-sizing: border-box; }}
        body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, sans-serif; background: #f5f7fa; padding: 20px; }}
        .container {{ max-width: 1200px; margin: 0 auto; }}
        .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; border-radius: 12px; margin-bottom: 20px; }}
        .header h1 {{ font-size: 28px; margin-bottom: 10px; }}
        .header .meta {{ opacity: 0.9; font-size: 14px; }}
        .summary-cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin-bottom: 20px; }}
        .summary-card {{ background: white; padding: 20px; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); text-align: center; }}
        .summary-card .value {{ font-size: 36px; font-weight: bold; color: #333; }}
        .summary-card .label {{ color: #666; font-size: 14px; margin-top: 5px; }}
        .summary-card.risk-high .value {{ color: #dc2626; }}
        .summary-card.risk-medium .value {{ color: #ca8a04; }}
        .summary-card.risk-low .value {{ color: #16a34a; }}
        .risk-chart {{ background: white; padding: 20px; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); margin-bottom: 20px; }}
        .risk-chart h3 {{ margin-bottom: 15px; color: #333; }}
        .bar-chart {{ display: flex; align-items: flex-end; gap: 20px; height: 150px; padding: 10px 0; }}
        .bar-item {{ display: flex; flex-direction: column; align-items: center; flex: 1; }}
        .bar {{ width: 60px; border-radius: 4px 4px 0 0; transition: height 0.3s ease; }}
        .bar-label {{ margin-top: 8px; font-size: 12px; color: #666; }}
        .bar-value {{ font-size: 14px; font-weight: bold; margin-bottom: 5px; }}
        .results {{ background: white; border-radius: 10px; box-shadow: 0 2px 8px rgba(0,0,0,0.08); overflow: hidden; }}
        .result-item {{ border-bottom: 1px solid #eee; }}
        .result-item:last-child {{ border-bottom: none; }}
        .result-header {{ padding: 20px; cursor: pointer; display: flex; justify-content: space-between; align-items: center; transition: background 0.2s; }}
        .result-header:hover {{ background: #f9fafb; }}
        .result-id {{ font-weight: 600; color: #333; }}
        .result-patient {{ color: #666; font-size: 14px; }}
        .risk-badge {{ padding: 6px 16px; border-radius: 20px; font-size: 14px; font-weight: 600; color: white; }}
        .risk-badge.extreme {{ background: #dc2626; }}
        .risk-badge.high {{ background: #ea580c; }}
        .risk-badge.medium {{ background: #ca8a04; }}
        .risk-badge.low {{ background: #16a34a; }}
        .result-details {{ display: none; padding: 0 20px 20px; background: #f9fafb; }}
        .result-details.active {{ display: block; }}
        .detail-section {{ margin-bottom: 15px; }}
        .detail-section h4 {{ color: #333; font-size: 14px; margin-bottom: 8px; padding-bottom: 5px; border-bottom: 1px solid #e5e7eb; }}
        .violation-item {{ background: white; border-radius: 8px; padding: 12px; margin-bottom: 10px; border-left: 4px solid; }}
        .violation-item.critical {{ border-left-color: #dc2626; }}
        .violation-item.high {{ border-left-color: #ea580c; }}
        .violation-item.medium {{ border-left-color: #ca8a04; }}
        .violation-item.low {{ border-left-color: #16a34a; }}
        .violation-header {{ display: flex; justify-content: space-between; margin-bottom: 5px; }}
        .violation-type {{ font-weight: 600; color: #333; }}
        .severity-tag {{ font-size: 12px; padding: 2px 8px; border-radius: 4px; color: white; }}
        .severity-tag.critical {{ background: #dc2626; }}
        .severity-tag.high {{ background: #ea580c; }}
        .severity-tag.medium {{ background: #ca8a04; }}
        .severity-tag.low {{ background: #16a34a; }}
        .violation-message {{ color: #666; font-size: 14px; margin-bottom: 5px; }}
        .violation-detail {{ color: #999; font-size: 12px; }}
        .recommendation {{ background: #fef3c7; border-radius: 8px; padding: 15px; margin-top: 15px; }}
        .recommendation h5 {{ color: #92400e; margin-bottom: 5px; }}
        .recommendation p {{ color: #a16207; font-size: 14px; }}
        .prescription-text {{ background: #f3f4f6; border-radius: 8px; padding: 15px; margin-top: 10px; font-family: monospace; font-size: 13px; color: #374151; white-space: pre-wrap; }}
        .no-violations {{ text-align: center; padding: 40px; color: #16a34a; }}
        .no-violations .icon {{ font-size: 48px; margin-bottom: 10px; }}
        .print-btn {{ position: fixed; bottom: 30px; right: 30px; background: #667eea; color: white; border: none; padding: 12px 24px; border-radius: 25px; cursor: pointer; font-size: 14px; box-shadow: 0 4px 12px rgba(102, 126, 234, 0.4); transition: transform 0.2s; }}
        .print-btn:hover {{ transform: scale(1.05); }}
        @media print {{ .print-btn, .result-header {{ display: none; }} .result-details {{ display: block !important; }} }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>🛡️ 康复处方安全检查报告</h1>
            <div class="meta">生成时间: {summary['generated_at']}</div>
        </div>

        <div class="summary-cards">
            <div class="summary-card">
                <div class="value">{summary['total']}</div>
                <div class="label">检查处方数</div>
            </div>
            <div class="summary-card risk-high">
                <div class="value">{summary['high_risk_count']}</div>
                <div class="label">高风险处方</div>
            </div>
            <div class="summary-card risk-medium">
                <div class="value">{summary['medium_risk_count']}</div>
                <div class="label">中风险处方</div>
            </div>
            <div class="summary-card risk-low">
                <div class="value">{summary['low_risk_count']}</div>
                <div class="label">低风险处方</div>
            </div>
        </div>

        <div class="risk-chart">
            <h3>📊 风险等级分布</h3>
            <div class="bar-chart">
                <div class="bar-item">
                    <div class="bar-value">{risk_chart_data['极高']}</div>
                    <div class="bar" style="height: {risk_chart_data['极高_bar']}px; background: #dc2626;"></div>
                    <div class="bar-label">极高</div>
                </div>
                <div class="bar-item">
                    <div class="bar-value">{risk_chart_data['高']}</div>
                    <div class="bar" style="height: {risk_chart_data['高_bar']}px; background: #ea580c;"></div>
                    <div class="bar-label">高</div>
                </div>
                <div class="bar-item">
                    <div class="bar-value">{risk_chart_data['中']}</div>
                    <div class="bar" style="height: {risk_chart_data['中_bar']}px; background: #ca8a04;"></div>
                    <div class="bar-label">中</div>
                </div>
                <div class="bar-item">
                    <div class="bar-value">{risk_chart_data['低']}</div>
                    <div class="bar" style="height: {risk_chart_data['低_bar']}px; background: #16a34a;"></div>
                    <div class="bar-label">低</div>
                </div>
            </div>
        </div>

        <div class="results">
            {self._generate_results_html(results)}
        </div>
    </div>

    <button class="print-btn" onclick="window.print()">🖨️ 打印报告</button>

    <script>
        function toggleDetails(element) {{
            const details = element.nextElementSibling;
            details.classList.toggle('active');
        }}

        // 响应式柱状图高度计算
        document.querySelectorAll('.bar').forEach(bar => {{
            const value = parseInt(bar.previousElementSibling.textContent);
            const maxHeight = 120;
            const maxValue = Math.max({risk_chart_data['极高']}, {risk_chart_data['高']}, {risk_chart_data['中']}, {risk_chart_data['低']}, 1);
            const height = value > 0 ? Math.max(10, (value / maxValue) * maxHeight) : 5;
            bar.style.height = height + 'px';
        }});
    </script>
</body>
</html>"""
        return html

    def _generate_results_html(self, results: List[CheckResult]) -> str:
        """生成结果列表的 HTML"""
        if not results:
            return '<div class="no-violations"><div class="icon">✅</div><p>暂无检查结果</p></div>'

        html_parts = []
        for i, result in enumerate(results):
            risk_class = result.risk_result.risk_level.lower()
            violations_html = self._generate_violations_html(result.violations)

            html_parts.append(f"""
        <div class="result-item">
            <div class="result-header" onclick="toggleDetails(this)">
                <div>
                    <div class="result-id">处方 #{result.prescription_id or i+1}</div>
                    <div class="result-patient">患者: {result.patient_id or '未知'}</div>
                </div>
                <div class="risk-badge {risk_class}">{result.risk_result.risk_level} ({result.risk_result.total_score}分)</div>
            </div>
            <div class="result-details">
                <div class="prescription-text">{result.prescription_text or '无原始文本'}</div>
                {violations_html}
            </div>
        </div>""")

        return "\n".join(html_parts)

    def _generate_violations_html(self, violations: List[RuleViolation]) -> str:
        """生成违规列表的 HTML"""
        if not violations:
            return '<div class="no-violations"><div class="icon">✅</div><p>未发现违规</p></div>'

        html_parts = []
        for v in violations:
            type_names = {
                "forbidden_pair": "禁忌互斥",
                "cross_forbidden": "跨技术互斥",
                "timing_window": "时间窗口",
                "parameter_bound": "参数超界",
            }
            type_name = type_names.get(v.violation_type, v.violation_type)

            html_parts.append(f"""
                <div class="violation-item {v.severity}">
                    <div class="violation-header">
                        <span class="violation-type">{type_name}: {v.technique_name}</span>
                        <span class="severity-tag {v.severity}">{v.severity.upper()}</span>
                    </div>
                    <div class="violation-message">{v.message}</div>
                    <div class="violation-detail">
                        证据: {v.evidence} | 规则: {v.violated_rule}
                    </div>
                </div>""")

        return "\n".join(html_parts)

    def _get_risk_chart_data(self, results: List[CheckResult]) -> Dict[str, Any]:
        """获取风险图表数据"""
        counts = {"极高": 0, "高": 0, "中": 0, "低": 0}
        for r in results:
            level = r.risk_result.risk_level
            if level in counts:
                counts[level] += 1

        max_val = max(max(counts.values()), 1)
        chart_data = {}
        for level, count in counts.items():
            chart_data[level] = count
            chart_data[f"{level}_bar"] = int((count / max_val) * 120) if count > 0 else 5

        return chart_data

    def _get_risk_color_map(self) -> Dict[str, str]:
        """获取风险颜色映射"""
        return {
            "极高": "#dc2626",
            "高": "#ea580c",
            "中": "#ca8a04",
            "低": "#16a34a",
        }

    def generate_csv_report(
        self,
        results: List[CheckResult],
        output_path: str
    ) -> None:
        """生成 CSV 格式报告

        Args:
            results: 检查结果列表
            output_path: 输出文件路径
        """
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        with open(output_file, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.writer(f)

            # 写入表头
            writer.writerow([
                "处方ID",
                "患者ID",
                "检查时间",
                "风险评分",
                "风险等级",
                "违规总数",
                "Critical数",
                "High数",
                "Medium数",
                "Low数",
                "禁忌互斥数",
                "跨技术互斥数",
                "时间窗口违规数",
                "参数超界数",
                "处置建议",
                "原始处方文本",
            ])

            # 写入数据行
            for result in results:
                writer.writerow([
                    result.prescription_id,
                    result.patient_id,
                    result.check_time,
                    result.risk_result.total_score,
                    result.risk_result.risk_level,
                    len(result.violations),
                    result.risk_result.severity_breakdown.get("critical", 0),
                    result.risk_result.severity_breakdown.get("high", 0),
                    result.risk_result.severity_breakdown.get("medium", 0),
                    result.risk_result.severity_breakdown.get("low", 0),
                    result.risk_result.type_breakdown.get("forbidden_pair", 0),
                    result.risk_result.type_breakdown.get("cross_forbidden", 0),
                    result.risk_result.type_breakdown.get("timing_window", 0),
                    result.risk_result.type_breakdown.get("parameter_bound", 0),
                    result.risk_result.recommendation,
                    result.prescription_text,
                ])

        logger.info(f"CSV 报告已生成: {output_path}")

    def _generate_summary(self, results: List[CheckResult]) -> Dict[str, Any]:
        """生成汇总信息

        Args:
            results: 检查结果列表

        Returns:
            汇总信息字典
        """
        if not results:
            return {
                "total": 0,
                "high_risk_count": 0,
                "medium_risk_count": 0,
                "low_risk_count": 0,
                "extreme_risk_count": 0,
                "total_violations": 0,
                "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            }

        high_risk = sum(1 for r in results if r.risk_result.risk_level == "高")
        medium_risk = sum(1 for r in results if r.risk_result.risk_level == "中")
        low_risk = sum(1 for r in results if r.risk_result.risk_level == "低")
        extreme_risk = sum(1 for r in results if r.risk_result.risk_level == "极高")
        total_violations = sum(len(r.violations) for r in results)

        return {
            "total": len(results),
            "high_risk_count": high_risk,
            "medium_risk_count": medium_risk,
            "low_risk_count": low_risk,
            "extreme_risk_count": extreme_risk,
            "total_violations": total_violations,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }


# 便捷函数
def generate_json_report(results: List[Dict[str, Any]], output_path: str) -> None:
    """便捷函数：生成 JSON 报告"""
    check_results = [CheckResult.from_dict(r) if isinstance(r, dict) else r for r in results]
    generator = ReportGenerator()
    generator.generate_json_report(check_results, output_path)


def generate_html_report(results: List[Dict[str, Any]], output_path: str) -> None:
    """便捷函数：生成 HTML 报告"""
    check_results = [CheckResult.from_dict(r) if isinstance(r, dict) else r for r in results]
    generator = ReportGenerator()
    generator.generate_html_report(check_results, output_path)


def generate_csv_report(results: List[Dict[str, Any]], output_path: str) -> None:
    """便捷函数：生成 CSV 报告"""
    check_results = [CheckResult.from_dict(r) if isinstance(r, dict) else r for r in results]
    generator = ReportGenerator()
    generator.generate_csv_report(check_results, output_path)


if __name__ == "__main__":
    # 简单测试
    logging.basicConfig(level=logging.INFO)

    from rules_engine import RuleViolation
    from risk_scorer import RiskScorer

    # 创建测试违规
    test_violations = [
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
    ]

    # 风险评分
    scorer = RiskScorer()
    risk_result = scorer.score_and_explain(test_violations)

    # 创建检查结果
    test_results = [
        CheckResult(
            prescription_id="RX20240426001",
            patient_id="P20240426001",
            prescription_text="患者左肱骨骨折急性期，行体外冲击波治疗，强度4.5bar，频率12Hz",
            violations=test_violations,
            risk_result=risk_result,
        ),
        CheckResult(
            prescription_id="RX20240426002",
            patient_id="P20240426002",
            prescription_text="患者右膝关节僵硬，行超声波治疗，强度1.5W/cm²，时间10分钟",
            violations=[],
            risk_result=scorer.score_and_explain([]),
        ),
    ]

    # 生成报告
    generator = ReportGenerator()

    print("生成 JSON 报告...")
    generator.generate_json_report(test_results, "test_report.json")

    print("生成 HTML 报告...")
    generator.generate_html_report(test_results, "test_report.html")

    print("生成 CSV 报告...")
    generator.generate_csv_report(test_results, "test_report.csv")

    print("报告生成完成!")
