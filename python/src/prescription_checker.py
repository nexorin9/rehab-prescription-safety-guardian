"""康复处方安全卫士 - 顶层检查器

整合所有核心模块，提供统一的处方安全检查接口：
- KnowledgeBaseLoader: 禁忌知识图谱
- PrescriptionNLPExtractor: NLP 语义提取
- RulesEngine: 互斥规则匹配
- RiskScorer: 多维度风险评分
- ReportGenerator: 多格式报告生成

Usage:
    checker = PrescriptionChecker()
    result = checker.check_prescription("患者左肱骨骨折急性期，行体外冲击波治疗")
    results = checker.check_batch(["处方1", "处方2"])
    results = checker.check_from_file("data/sample.json")
"""

import json
import csv
import hashlib
import logging
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple
from datetime import datetime

try:
    from .knowledge_base import KnowledgeBaseLoader
    from .nlp_extractor import PrescriptionNLPExtractor
    from .rules_engine import RulesEngine, RuleViolation, PrescriptionCheckContext
    from .risk_scorer import RiskScorer
    from .report_generator import ReportGenerator, CheckResult
    from .prescription import Prescription
except ImportError:
    from knowledge_base import KnowledgeBaseLoader
    from nlp_extractor import PrescriptionNLPExtractor
    from rules_engine import RulesEngine, RuleViolation, PrescriptionCheckContext
    from risk_scorer import RiskScorer
    from report_generator import ReportGenerator, CheckResult
    from prescription import Prescription

logger = logging.getLogger(__name__)


class PrescriptionChecker:
    """康复处方安全检查顶层整合器

    提供单处方检查、批量检查、文件批量检查三种接口，
    内置结果缓存避免重复计算。
    """

    def __init__(
        self,
        kb_path: Optional[str] = None,
        template_dir: Optional[str] = None,
        enable_cache: bool = True,
    ):
        """初始化处方检查器

        Args:
            kb_path: 知识库 YAML 文件路径
            template_dir: HTML 报告模板目录
            enable_cache: 是否启用结果缓存
        """
        self._kb_path = kb_path
        self._template_dir = template_dir

        # 延迟初始化各组件（按需加载）
        self._kb_loader: Optional[KnowledgeBaseLoader] = None
        self._nlp_extractor: Optional[PrescriptionNLPExtractor] = None
        self._rules_engine: Optional[RulesEngine] = None
        self._risk_scorer: Optional[RiskScorer] = None
        self._report_generator: Optional[ReportGenerator] = None

        # 结果缓存（key: 处方文本的 MD5，value: CheckResult）
        self._cache: Dict[str, CheckResult] = {}
        self._enable_cache = enable_cache

    # ── 组件懒加载 ────────────────────────────────────────────────

    def _get_kb_loader(self) -> KnowledgeBaseLoader:
        """获取知识库加载器（延迟初始化）"""
        if self._kb_loader is None:
            if not self._kb_path:
                raise ValueError("知识库路径未指定，请先调用 set_kb_path() 或在构造函数中传入")
            self._kb_loader = KnowledgeBaseLoader(self._kb_path)
            self._kb_loader.load_yaml()
            logger.info(f"知识库加载完成: {self._kb_path}")
        return self._kb_loader

    def _get_nlp_extractor(self) -> PrescriptionNLPExtractor:
        """获取 NLP 抽取引擎（延迟初始化）"""
        if self._nlp_extractor is None:
            try:
                kb = self._get_kb_loader()
                self._nlp_extractor = PrescriptionNLPExtractor(kb)
            except Exception:
                self._nlp_extractor = PrescriptionNLPExtractor(None)
            logger.info("NLP 抽取引擎初始化完成")
        return self._nlp_extractor

    def _get_rules_engine(self) -> RulesEngine:
        """获取规则引擎（延迟初始化）"""
        if self._rules_engine is None:
            try:
                kb = self._get_kb_loader()
                self._rules_engine = RulesEngine(kb)
            except Exception:
                self._rules_engine = RulesEngine(None)
            logger.info("规则引擎初始化完成")
        return self._rules_engine

    def _get_risk_scorer(self) -> RiskScorer:
        """获取风险评分器（延迟初始化）"""
        if self._risk_scorer is None:
            self._risk_scorer = RiskScorer()
            logger.info("风险评分器初始化完成")
        return self._risk_scorer

    def _get_report_generator(self) -> ReportGenerator:
        """获取报告生成器（延迟初始化）"""
        if self._report_generator is None:
            self._report_generator = ReportGenerator(self._template_dir)
            logger.info("报告生成器初始化完成")
        return self._report_generator

    # ── 公共接口 ─────────────────────────────────────────────────

    def set_kb_path(self, kb_path: str) -> "PrescriptionChecker":
        """设置知识库路径

        Args:
            kb_path: 知识库 YAML 文件路径

        Returns:
            self，支持链式调用
        """
        self._kb_path = kb_path
        self._kb_loader = None  # 重置，下次访问时重新加载
        return self

    def set_template_dir(self, template_dir: str) -> "PrescriptionChecker":
        """设置 HTML 模板目录

        Args:
            template_dir: 模板目录路径

        Returns:
            self，支持链式调用
        """
        self._template_dir = template_dir
        self._report_generator = None  # 重置
        return self

    def reload_kb(self) -> "PrescriptionChecker":
        """热重载知识库"""
        if self._kb_loader is not None:
            self._kb_loader.reload()
            logger.info("知识库热重载完成")
        return self

    def clear_cache(self) -> "PrescriptionChecker":
        """清空结果缓存"""
        self._cache.clear()
        logger.info("结果缓存已清空")
        return self

    def check_prescription(
        self,
        text: str,
        prescription_id: Optional[str] = None,
        patient_id: Optional[str] = None,
        use_cache: bool = True,
    ) -> CheckResult:
        """检查单条处方文本

        完整流程：NLP 提取 → 规则匹配 → 风险评分 → 结果封装。

        Args:
            text: 处方文本
            prescription_id: 处方ID（若为 None 则自动生成）
            patient_id: 患者ID（若为 None 则尝试从文本提取）
            use_cache: 是否使用缓存（默认 True）

        Returns:
            CheckResult 检查结果对象
        """
        # 检查缓存
        cache_key = self._make_cache_key(text)
        if use_cache and self._enable_cache and cache_key in self._cache:
            logger.debug(f"命中缓存: {cache_key[:8]}...")
            cached = self._cache[cache_key]
            # 允许用新 ID 覆盖（不影响核心结果）
            if prescription_id:
                cached.prescription_id = prescription_id
            if patient_id:
                cached.patient_id = patient_id
            return cached

        # 生成 ID
        if not prescription_id:
            prescription_id = self._generate_id(text)

        # NLP 提取
        nlp_result = self._extract_prescription(text)

        # 构建检查上下文
        context = PrescriptionCheckContext.from_nlp_result(
            nlp_result,
            patient_id=patient_id or "",
            raw_text=text,
        )

        # 规则匹配（所有检查项）
        violations = self._match_rules(context)

        # 风险评分
        risk_result = self._score_risk(violations)

        # 封装结果
        result = CheckResult(
            prescription_id=prescription_id,
            patient_id=patient_id or context.patient_id,
            prescription_text=text,
            violations=violations,
            risk_result=risk_result,
            check_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            metadata={
                "nlp_techniques": [t.canonical for t in nlp_result.get("techniques", [])],
                "nlp_diagnoses": [d.name for d in nlp_result.get("diagnoses", [])],
                "nlp_timing": nlp_result.get("timing").phase if nlp_result.get("timing") else None,
            },
        )

        # 写入缓存
        if self._enable_cache:
            self._cache[cache_key] = result

        logger.info(
            f"处方检查完成: {prescription_id}, "
            f"风险={risk_result.risk_level}({risk_result.total_score}分), "
            f"违规={len(violations)}项"
        )

        return result

    def check_batch(
        self,
        texts: List[str],
        base_prescription_id: Optional[str] = None,
        base_patient_id: Optional[str] = None,
        use_cache: bool = True,
    ) -> List[CheckResult]:
        """批量检查多条处方

        Args:
            texts: 处方文本列表
            base_prescription_id: 处方 ID 前缀（最终 ID = prefix_N）
            base_patient_id: 患者 ID 前缀
            use_cache: 是否使用缓存

        Returns:
            CheckResult 列表
        """
        results = []

        for i, text in enumerate(texts):
            prescription_id = f"{base_prescription_id}_{i+1}" if base_prescription_id else None
            patient_id = f"{base_patient_id}_{i+1}" if base_patient_id else None

            result = self.check_prescription(
                text,
                prescription_id=prescription_id,
                patient_id=patient_id,
                use_cache=use_cache,
            )
            results.append(result)

        logger.info(f"批量检查完成: {len(texts)} 条处方")
        return results

    def check_from_file(
        self,
        file_path: str,
        use_cache: bool = True,
    ) -> List[CheckResult]:
        """从文件加载并检查处方

        支持 JSON 和 CSV 两种格式。

        JSON 格式（每条记录须包含 text 字段）：
        [
            {"text": "处方文本1"},
            {"text": "处方文本2", "patient_id": "P001", "prescription_id": "RX001"}
        ]

        CSV 格式（须包含 text 列）：
        text,patient_id,prescription_date
        处方文本1,P001,2026-04-26

        Args:
            file_path: 文件路径（.json 或 .csv）
            use_cache: 是否使用缓存

        Returns:
            CheckResult 列表
        """
        path = Path(file_path)
        if not path.exists():
            raise FileNotFoundError(f"文件不存在: {file_path}")

        suffix = path.suffix.lower()

        if suffix == ".json":
            records = self._load_json(file_path)
        elif suffix == ".csv":
            records = self._load_csv(file_path)
        else:
            raise ValueError(f"不支持的文件格式: {suffix}，仅支持 .json 和 .csv")

        results = []
        for i, rec in enumerate(records):
            text = rec.get("text", "")
            if not text or not text.strip():
                logger.warning(f"第 {i+1} 条记录文本为空，跳过")
                continue

            prescription_id = rec.get("prescription_id", f"file_{i+1}")
            patient_id = rec.get("patient_id", "")

            result = self.check_prescription(
                text,
                prescription_id=prescription_id,
                patient_id=patient_id,
                use_cache=use_cache,
            )
            results.append(result)

        logger.info(f"文件批量检查完成: {file_path}, 共 {len(results)} 条")
        return results

    def check_prescription_obj(
        self,
        prescription: Prescription,
        prescription_id: Optional[str] = None,
        use_cache: bool = False,
    ) -> CheckResult:
        """检查已结构化的 Prescription 对象

        与 check_prescription(text) 的区别在于：
        输入已是结构化 Prescription 数据模型，
        跳过 NLP 提取，直接使用已有结构。

        Args:
            prescription: Prescription 对象
            prescription_id: 处方ID
            use_cache: 是否使用缓存

        Returns:
            CheckResult 检查结果
        """
        if not prescription_id:
            prescription_id = f"RX_{prescription.patient_id}"

        # 从 Prescription 构建 NLP 结果格式（供规则引擎使用）
        from nlp_extractor import TechniqueEntry, DiagnosisEntry, TimingEntry

        techniques = []
        for pt in prescription.techniques:
            tech_entry = TechniqueEntry(
                canonical=pt.name,
                technique_id="",  # 由规则引擎通过知识库映射
                original_text=pt.name,
                parameters=pt.parameters,
                timing=pt.timing,
                confidence=1.0,
            )
            techniques.append(tech_entry)

        # 构造 DiagnosisEntry（从 diagnosis 文本简单解析）
        diagnoses = []
        if prescription.diagnosis:
            from nlp_extractor import PrescriptionNLPExtractor
            extractor = self._get_nlp_extractor()
            diag_list = extractor.extract_diagnosis(prescription.diagnosis)
            diagnoses = diag_list

        nlp_result = {
            "techniques": techniques,
            "diagnoses": diagnoses,
            "timing": None,
            "parameters": prescription.get_all_parameters(),
        }

        context = PrescriptionCheckContext(
            patient_id=prescription.patient_id,
            diagnosis_text=prescription.diagnosis,
            prescription_date=prescription.prescription_date,
            techniques=techniques,
            diagnoses=diagnoses,
            raw_text=prescription.diagnosis,
            parameters=nlp_result["parameters"],
        )

        violations = self._match_rules(context)
        risk_result = self._score_risk(violations)

        return CheckResult(
            prescription_id=prescription_id,
            patient_id=prescription.patient_id,
            prescription_text=prescription.get_text_representation(),
            violations=violations,
            risk_result=risk_result,
            check_time=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            metadata={
                "nlp_techniques": prescription.get_technique_names(),
                "nlp_diagnoses": [prescription.diagnosis],
                "source": "Prescription_object",
            },
        )

    # ── 内部流程 ─────────────────────────────────────────────────

    def _extract_prescription(self, text: str) -> Dict[str, Any]:
        """NLP 提取处方信息"""
        extractor = self._get_nlp_extractor()
        return extractor.extract_all(text)

    def _match_rules(self, context: PrescriptionCheckContext) -> List[RuleViolation]:
        """执行规则匹配"""
        engine = self._get_rules_engine()
        try:
            kb = self._get_kb_loader()
        except Exception:
            kb = None

        # 综合所有检查
        return engine.check_all(context, kb=kb)

    def _score_risk(self, violations: List[RuleViolation]):
        """执行风险评分"""
        scorer = self._get_risk_scorer()
        return scorer.score_and_explain(violations)

    # ── 文件加载 ─────────────────────────────────────────────────

    def _load_json(self, file_path: str) -> List[Dict[str, Any]]:
        """从 JSON 文件加载记录"""
        with open(file_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        if isinstance(data, list):
            return data
        elif isinstance(data, dict):
            # 单条记录包装为列表
            return [data]
        else:
            raise ValueError(f"JSON 文件格式无效: {file_path}")

    def _load_csv(self, file_path: str) -> List[Dict[str, Any]]:
        """从 CSV 文件加载记录"""
        records = []
        with open(file_path, "r", encoding="utf-8-sig") as f:
            reader = csv.DictReader(f)
            for row in reader:
                if "text" not in row or not row["text"].strip():
                    continue
                records.append(row)
        return records

    # ── 辅助方法 ─────────────────────────────────────────────────

    @staticmethod
    def _make_cache_key(text: str) -> str:
        """生成缓存 key（文本 MD5）"""
        return hashlib.md5(text.encode("utf-8")).hexdigest()

    @staticmethod
    def _generate_id(text: str) -> str:
        """生成短 ID（时间戳 + 文本 MD5 前4位）"""
        timestamp = datetime.now().strftime("%m%d%H%M%S")
        text_hash = hashlib.md5(text.encode("utf-8")).hexdigest()[:4]
        return f"RX_{timestamp}_{text_hash}"

    def get_cache_stats(self) -> Dict[str, int]:
        """获取缓存统计"""
        return {
            "enabled": self._enable_cache,
            "size": len(self._cache),
        }

    def get_kb_stats(self) -> Dict[str, Any]:
        """获取知识库统计信息"""
        try:
            kb = self._get_kb_loader()
            return kb.get_stats()
        except Exception:
            return {}


# ── 便捷函数 ─────────────────────────────────────────────────────

def check(
    text: str,
    kb_path: Optional[str] = None,
    **kwargs,
) -> CheckResult:
    """便捷函数：单条处方检查

    Args:
        text: 处方文本
        kb_path: 知识库路径
        **kwargs: 其他参数传递给 PrescriptionChecker

    Returns:
        CheckResult 对象
    """
    checker = PrescriptionChecker(kb_path=kb_path)
    return checker.check_prescription(text, **kwargs)


def batch_check(
    texts: List[str],
    kb_path: Optional[str] = None,
    **kwargs,
) -> List[CheckResult]:
    """便捷函数：批量检查

    Args:
        texts: 处方文本列表
        kb_path: 知识库路径
        **kwargs: 其他参数

    Returns:
        CheckResult 列表
    """
    checker = PrescriptionChecker(kb_path=kb_path)
    return checker.check_batch(texts, **kwargs)


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")

    # 尝试自动定位知识库
    default_kb = Path(__file__).parent.parent.parent / "data" / "knowledge_base.yaml"
    kb_path = str(default_kb) if default_kb.exists() else None

    if not kb_path:
        print("警告: 未找到知识库文件，仅演示框架")
        sys.exit(0)

    checker = PrescriptionChecker(kb_path=kb_path)

    # 测试用例
    test_cases = [
        {
            "name": "高风险：骨折急性期 + 冲击波",
            "text": "患者左肱骨骨折急性期，行体外冲击波治疗，强度3.5bar，频率12Hz",
        },
        {
            "name": "中风险：参数超界",
            "text": "患者腰部疼痛，行超短波治疗，剂量120W（超出上限100W），时间20分钟",
        },
        {
            "name": "低风险：正常处方",
            "text": "患者右膝关节僵硬，行超声波治疗，强度1.5W/cm²，时间10分钟",
        },
    ]

    print("=" * 70)
    print("康复处方安全卫士 - 检查器演示")
    print("=" * 70)

    for tc in test_cases:
        print(f"\n【{tc['name']}】")
        print(f"原文: {tc['text']}")

        result = checker.check_prescription(tc["text"])

        print(f"风险: {result.risk_result.risk_level} ({result.risk_result.total_score}分)")
        print(f"违规数: {len(result.violations)}")

        if result.violations:
            for v in result.violations:
                print(f"  - [{v.severity.upper()}] {v.message}")

        print()

    # 缓存统计
    print("缓存统计:", checker.get_cache_stats())
