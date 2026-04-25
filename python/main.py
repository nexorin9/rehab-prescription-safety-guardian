"""康复处方安全卫士 - CLI 入口

Usage:
    python main.py --text "患者左肱骨骨折急性期，行体外冲击波治疗"
    python main.py --file data/sample.json --output result.json --format json
    python main.py --batch-dir data/prescriptions/ --format html
    python main.py --reload-kb --text "患者腰痛，行超短波治疗"
"""

import argparse
import logging
import sys
from pathlib import Path
from typing import Optional, List

# 添加 src 目录到路径
sys.path.insert(0, str(Path(__file__).parent / "src"))

try:
    from src.prescription_checker import PrescriptionChecker
    from src.report_generator import ReportGenerator, CheckResult
except ImportError:
    from prescription_checker import PrescriptionChecker
    from report_generator import ReportGenerator, CheckResult

# 配置日志
logging.basicConfig(
    level=logging.INFO,
    format="%(levelname)s: %(message)s"
)
logger = logging.getLogger(__name__)


def setup_parser() -> argparse.ArgumentParser:
    """设置命令行参数解析器"""
    parser = argparse.ArgumentParser(
        prog="rehab-check",
        description="🛡️ 康复处方安全卫士 - 在处方提交前检测安全性风险",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
示例用法:
  # 单条处方检查
  python main.py --text "患者左肱骨骨折急性期，行体外冲击波治疗"

  # 从文件检查
  python main.py --file data/sample.json --output result.json --format json

  # 批量检查目录
  python main.py --batch-dir data/prescriptions/ --format html --output reports/

  # 详细输出模式
  python main.py --text "患者腰痛..." --verbose

  # 热重载知识库
  python main.py --reload-kb --text "患者腰痛..."

输出格式:
  json  - 结构化 JSON，便于程序处理
  html  - 可视化 HTML 报表（带风险色块、违规列表、打印按钮）
  csv   - 表格 CSV（便于 Excel 二次分析）
  cli   - 命令行彩色输出（默认）
"""
    )

    # 输入模式（互斥）
    input_group = parser.add_mutually_exclusive_group(required=True)
    input_group.add_argument(
        "--text",
        type=str,
        help="处方文本（单条检查）"
    )
    input_group.add_argument(
        "--file",
        type=str,
        help="处方文件路径（.json 或 .csv）"
    )
    input_group.add_argument(
        "--batch-dir",
        type=str,
        help="处方文件目录（批量检查该目录下所有 .json/.csv 文件）"
    )

    # 输出选项
    parser.add_argument(
        "--output", "-o",
        type=str,
        help="输出文件路径（默认输出到 stdout）"
    )
    parser.add_argument(
        "--format", "-f",
        type=str,
        choices=["json", "html", "csv", "cli"],
        default="cli",
        help="输出格式（默认: cli）"
    )

    # 知识库选项
    parser.add_argument(
        "--kb-path",
        type=str,
        help="知识库 YAML 文件路径（默认: data/knowledge_base.yaml）"
    )
    parser.add_argument(
        "--template-dir",
        type=str,
        help="HTML 模板目录（默认: templates/）"
    )
    parser.add_argument(
        "--reload-kb",
        action="store_true",
        help="热重载知识库（检查前重新加载知识库）"
    )

    # 其他选项
    parser.add_argument(
        "--verbose", "-v",
        action="store_true",
        help="详细输出模式（显示完整违规信息）"
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="禁用结果缓存"
    )
    parser.add_argument(
        "--prescription-id",
        type=str,
        help="指定处方 ID（单条检查时使用）"
    )
    parser.add_argument(
        "--patient-id",
        type=str,
        help="指定患者 ID（单条检查时使用）"
    )
    parser.add_argument(
        "--log-level",
        type=str,
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="日志级别（默认: INFO）"
    )

    return parser


def get_default_paths() -> tuple:
    """获取默认路径

    Returns:
        (kb_path, template_dir) 元组
    """
    # 相对于 main.py 的路径计算
    base_dir = Path(__file__).parent.parent
    kb_path = base_dir / "data" / "knowledge_base.yaml"
    template_dir = base_dir / "templates"

    return str(kb_path), str(template_dir)


def configure_logging(verbose: bool, log_level: str) -> None:
    """配置日志级别"""
    level = getattr(logging, log_level.upper(), logging.INFO)
    if verbose:
        level = logging.DEBUG

    logging.getLogger().setLevel(level)

    # 设置第三方库日志为 WARNING
    logging.getLogger("urllib3").setLevel(logging.WARNING)
    logging.getLogger("requests").setLevel(logging.WARNING)


def print_cli_result(result: CheckResult, verbose: bool = False) -> None:
    """在 CLI 模式打印检查结果"""
    risk_icons = {
        "极高": "🔴",
        "高": "🟠",
        "中": "🟡",
        "低": "🟢"
    }
    risk_colors = {
        "极高": "\033[91m",  # 红色
        "高": "\033[33m",   # 黄色
        "中": "\033[93m",   # 浅黄色
        "低": "\033[92m",   # 绿色
    }
    reset_color = "\033[0m"

    icon = risk_icons.get(result.risk_result.risk_level, "⚪")
    color = risk_colors.get(result.risk_result.risk_level, "")

    print(f"\n{'='*60}")
    print(f"{icon} 处方检查结果")
    print(f"{'='*60}")
    print(f"处方ID: {result.prescription_id}")
    print(f"患者ID: {result.patient_id}")
    print(f"检查时间: {result.check_time}")
    print(f"{color}风险等级: {result.risk_result.risk_level} ({result.risk_result.total_score}分){reset_color}")

    if verbose:
        print(f"\n【处置建议】")
        print(f"  {result.risk_result.recommendation}")

        print(f"\n【风险说明】")
        print(f"  {result.risk_result.explanation}")

    if result.violations:
        print(f"\n【违规列表】({len(result.violations)} 项)")
        for i, v in enumerate(result.violations, 1):
            severity_icons = {
                "critical": "🔴",
                "high": "🟠",
                "medium": "🟡",
                "low": "🟢"
            }
            icon = severity_icons.get(v.severity, "⚪")
            print(f"  {i}. {icon} [{v.severity.upper()}] {v.message}")
            if verbose:
                print(f"     技术: {v.technique_name}")
                print(f"     证据: {v.evidence}")
                print(f"     规则: {v.violated_rule}")
                if v.contraindication_name:
                    print(f"     禁忌证: {v.contraindication_name}")
    else:
        print(f"\n✅ 未发现违规项目")

    if verbose and result.metadata:
        print(f"\n【NLP 解析结果】")
        if result.metadata.get("nlp_techniques"):
            print(f"  识别技术: {', '.join(result.metadata['nlp_techniques'])}")
        if result.metadata.get("nlp_diagnoses"):
            print(f"  识别诊断: {', '.join(result.metadata['nlp_diagnoses'])}")
        if result.metadata.get("nlp_timing"):
            print(f"  识别阶段: {result.metadata['nlp_timing']}")


def print_batch_summary(results: List[CheckResult], format_name: str) -> None:
    """打印批量检查汇总"""
    total = len(results)
    extreme = sum(1 for r in results if r.risk_result.risk_level == "极高")
    high = sum(1 for r in results if r.risk_result.risk_level == "高")
    medium = sum(1 for r in results if r.risk_result.risk_level == "中")
    low = sum(1 for r in results if r.risk_result.risk_level == "低")

    print(f"\n{'='*60}")
    print(f"📊 批量检查汇总")
    print(f"{'='*60}")
    print(f"总处方数: {total}")
    print(f"🔴 极高风险: {extreme}")
    print(f"🟠 高风险: {high}")
    print(f"🟡 中风险: {medium}")
    print(f"🟢 低风险: {low}")

    if format_name != "cli":
        print(f"\n报告已生成: 详见输出文件")


def check_single_prescription(
    checker: PrescriptionChecker,
    text: str,
    format_name: str,
    output_path: Optional[str],
    prescription_id: Optional[str],
    patient_id: Optional[str],
    verbose: bool,
    reload_kb: bool,
    no_cache: bool
) -> CheckResult:
    """检查单条处方"""
    if reload_kb:
        checker.reload_kb()

    result = checker.check_prescription(
        text,
        prescription_id=prescription_id,
        patient_id=patient_id,
        use_cache=not no_cache
    )

    return result


def check_from_file(
    checker: PrescriptionChecker,
    file_path: str,
    format_name: str,
    output_path: Optional[str],
    reload_kb: bool,
    no_cache: bool
) -> List[CheckResult]:
    """从文件检查"""
    if reload_kb:
        checker.reload_kb()

    results = checker.check_from_file(file_path, use_cache=not no_cache)

    # 生成报告
    if format_name != "cli" and output_path:
        _generate_report(results, format_name, output_path, checker)

    return results


def check_batch_dir(
    checker: PrescriptionChecker,
    batch_dir: str,
    format_name: str,
    output_dir: Optional[str],
    reload_kb: bool,
    no_cache: bool
) -> List[CheckResult]:
    """批量检查目录"""
    if reload_kb:
        checker.reload_kb()

    batch_path = Path(batch_dir)
    if not batch_path.exists():
        raise FileNotFoundError(f"目录不存在: {batch_dir}")

    if not batch_path.is_dir():
        raise NotADirectoryError(f"不是有效目录: {batch_dir}")

    # 收集所有文件
    files = []
    for ext in ["*.json", "*.csv"]:
        files.extend(batch_path.glob(ext))

    if not files:
        logger.warning(f"目录中没有找到 .json 或 .csv 文件: {batch_dir}")
        return []

    logger.info(f"找到 {len(files)} 个文件待检查")

    all_results = []
    for file_path in files:
        logger.info(f"正在检查: {file_path.name}")
        try:
            results = checker.check_from_file(str(file_path), use_cache=not no_cache)
            all_results.extend(results)
        except Exception as e:
            logger.error(f"处理文件失败 {file_path.name}: {e}")

    # 生成汇总报告
    if format_name != "cli":
        output_path = output_dir or "batch_report"
        if format_name == "json":
            output_path += ".json"
        elif format_name == "html":
            output_path += ".html"
        elif format_name == "csv":
            output_path += ".csv"

        _generate_report(all_results, format_name, output_path, checker)

    return all_results


def _generate_report(
    results: List[CheckResult],
    format_name: str,
    output_path: str,
    checker: PrescriptionChecker
) -> None:
    """生成报告文件"""
    generator = ReportGenerator()

    if format_name == "json":
        generator.generate_json_report(results, output_path)
    elif format_name == "html":
        generator.generate_html_report(results, output_path)
    elif format_name == "csv":
        generator.generate_csv_report(results, output_path)

    logger.info(f"报告已生成: {output_path}")


def main(args: Optional[List[str]] = None) -> int:
    """主入口函数

    Args:
        args: 命令行参数（默认为 sys.argv）

    Returns:
        退出码（0=成功，1=错误）
    """
    parser = setup_parser()
    parsed_args = parser.parse_args(args)

    # 配置日志
    configure_logging(parsed_args.verbose, parsed_args.log_level)

    # 获取路径
    kb_path, template_dir = get_default_paths()

    # 命令行指定的路径优先
    if parsed_args.kb_path:
        kb_path = parsed_args.kb_path
    if parsed_args.template_dir:
        template_dir = parsed_args.template_dir

    # 检查知识库是否存在
    if not Path(kb_path).exists():
        logger.warning(f"知识库文件不存在: {kb_path}")
        logger.warning("将使用默认规则进行检查（无知识库校验）")

    # 初始化检查器
    try:
        checker = PrescriptionChecker(
            kb_path=kb_path,
            template_dir=template_dir,
            enable_cache=not parsed_args.no_cache
        )
    except Exception as e:
        logger.error(f"初始化检查器失败: {e}")
        return 1

    try:
        # 根据输入模式执行检查
        if parsed_args.text:
            # 单条检查
            result = check_single_prescription(
                checker=checker,
                text=parsed_args.text,
                format_name=parsed_args.format,
                output_path=parsed_args.output,
                prescription_id=parsed_args.prescription_id,
                patient_id=parsed_args.patient_id,
                verbose=parsed_args.verbose,
                reload_kb=parsed_args.reload_kb,
                no_cache=parsed_args.no_cache
            )

            if parsed_args.format == "cli":
                print_cli_result(result, verbose=parsed_args.verbose)
            elif parsed_args.format != "cli" and parsed_args.output:
                generator = ReportGenerator(template_dir)
                if parsed_args.format == "json":
                    generator.generate_json_report([result], parsed_args.output)
                elif parsed_args.format == "html":
                    generator.generate_html_report([result], parsed_args.output)
                elif parsed_args.format == "csv":
                    generator.generate_csv_report([result], parsed_args.output)
                print(f"✅ 报告已生成: {parsed_args.output}")

        elif parsed_args.file:
            # 文件检查
            if not Path(parsed_args.file).exists():
                logger.error(f"文件不存在: {parsed_args.file}")
                return 1

            results = check_from_file(
                checker=checker,
                file_path=parsed_args.file,
                format_name=parsed_args.format,
                output_path=parsed_args.output,
                reload_kb=parsed_args.reload_kb,
                no_cache=parsed_args.no_cache
            )

            if parsed_args.format == "cli":
                for result in results:
                    print_cli_result(result, verbose=parsed_args.verbose)
                print_batch_summary(results, parsed_args.format)
            else:
                print(f"✅ 已处理 {len(results)} 条处方")
                if parsed_args.output:
                    print(f"✅ 报告已生成: {parsed_args.output}")

        elif parsed_args.batch_dir:
            # 批量检查
            results = check_batch_dir(
                checker=checker,
                batch_dir=parsed_args.batch_dir,
                format_name=parsed_args.format,
                output_dir=parsed_args.output,
                reload_kb=parsed_args.reload_kb,
                no_cache=parsed_args.no_cache
            )

            if parsed_args.format == "cli":
                print_batch_summary(results, parsed_args.format)
            else:
                print(f"\n✅ 批量检查完成，共 {len(results)} 条处方")

        return 0

    except KeyboardInterrupt:
        logger.info("\n操作已取消")
        return 130
    except Exception as e:
        logger.error(f"执行出错: {e}")
        if parsed_args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    sys.exit(main())