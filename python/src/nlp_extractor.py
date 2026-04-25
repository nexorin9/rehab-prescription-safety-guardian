"""康复处方安全卫士 - 康复处方 NLP 抽取引擎

从康复理疗处方文本中提取结构化信息：
- 理疗技术名称（支持别名/缩写识别）
- 技术参数（强度/频次/时间）
- 治疗阶段（急性期/恢复期/维持期）
- 关联诊断

使用正则 + 词典匹配，无需 LLM 调用。

Usage:
    extractor = PrescriptionNLPExtractor()
    techniques = extractor.extract_technique("患者行超短波治疗，强度80W，时间20分钟")
    params = extractor.extract_parameters("冲击波治疗，强度3.0bar，频率10Hz", "冲击波")
    timing = extractor.extract_timing("骨折急性期，行超短波治疗")
    diagnosis = extractor.extract_diagnosis("诊断：左肱骨骨折急性期")
"""

import re
import logging
from typing import Dict, List, Optional, Set, Tuple, Any
from dataclasses import dataclass, field

try:
    from .knowledge_base import KnowledgeBaseLoader
except ImportError:
    from knowledge_base import KnowledgeBaseLoader

logger = logging.getLogger(__name__)


@dataclass
class TechniqueEntry:
    """技术条目"""
    canonical: str
    technique_id: str
    original_text: str
    parameters: Dict[str, str] = field(default_factory=dict)
    timing: Optional[str] = None
    confidence: float = 1.0


@dataclass
class DiagnosisEntry:
    """诊断条目"""
    name: str
    contraindication_id: Optional[str] = None
    original_text: str = ""
    confidence: float = 1.0


@dataclass
class TimingEntry:
    """治疗阶段条目"""
    phase: str  # acute, recovery, maintenance
    original_text: str
    confidence: float = 1.0


class PrescriptionNLPExtractor:
    """康复处方 NLP 抽取引擎

    从处方文本中提取结构化信息，支持多种处方格式和表达习惯。

    治疗阶段映射：
    - 急性期：急性、伤后72h内、骨折4周内
    - 恢复期：恢复期、愈合期、康复期
    - 维持期：维持期、后期、随访期
    """

    # 治疗阶段关键词映射
    TIMING_PATTERNS = {
        "acute": [
            r"急性期",
            r"伤后\d+[hH时]",
            r"骨折\d+周内",
            r"损伤急性",
            r"炎症急性",
            r"发病\d+天内?",
        ],
        "recovery": [
            r"恢复期",
            r"愈合期",
            r"康复期",
            r"骨折\d+-\d+周",
            r"伤后\d+天",
        ],
        "maintenance": [
            r"维持期",
            r"后期",
            r"随访期",
            r"出院后",
            r"日常",
        ],
    }

    # 参数正则模式
    PARAM_PATTERNS = {
        "强度": [
            r"强度\s*[：:]\s*(\d+\.?\d*)\s*(bar|W|mA|Hz|cm²|°C|kg|次|分钟|分|小时|h)?",
            r"(\d+\.?\d*)\s*(bar|W|mA|Hz|cm²|°C|kg)",
            r"功率\s*[：:]\s*(\d+\.?\d*)\s*W",
            r"电流\s*[：:]\s*(\d+\.?\d*)\s*mA",
        ],
        "频率": [
            r"频率\s*[：:]\s*(\d+\.?\d*)\s*Hz",
            r"(\d+\.?\d*)\s*Hz",
        ],
        "时间": [
            r"时间\s*[：:]\s*(\d+\.?\d*)\s*(分钟|分|min|小时|h|秒|s)(?!z)",  # 负向前瞻避免匹配Hz
            r"(\d+\.?\d*)\s*(分钟|分|min|小时|h|秒|s)(?!z)",
        ],
        "次数": [
            r"次数\s*[：:]\s*(\d+)\s*次",
            r"(\d+)\s*次",
        ],
        "温度": [
            r"温度\s*[：:]\s*(\d+\.?\d*)\s*°?C",
            r"(\d+\.?\d*)\s*°?C",
        ],
        "牵引力": [
            r"牵引力\s*[：:]\s*(\d+\.?\d*)\s*kg",
            r"(\d+\.?\d*)\s*kg",
        ],
    }

    # 诊断关键词模式
    DIAGNOSIS_PATTERNS = [
        r"诊断[：:]\s*(.+?)(?=,|。|；|\n|$)",
        r"印象[：:]\s*(.+?)(?=,|。|；|\n|$)",
        r"病情[：:]\s*(.+?)(?=,|。|；|\n|$)",
        r"临床诊断[：:]\s*(.+?)(?=,|。|；|\n|$)",
    ]

    # 常见诊断关键词
    DIAGNOSIS_KEYWORDS = {
        "骨折": ["骨折", "肱骨", "股骨", "胫骨", "腓骨", "桡骨", "尺骨", "椎体"],
        "软组织损伤": ["软组织", "韧带", "肌肉", "肌腱", "拉伤", "扭伤"],
        "深静脉血栓": ["DVT", "深静脉血栓", "下肢静脉血栓"],
        "心血管支架": ["支架", "冠脉支架", "PCI"],
        "心脏起搏器": ["起搏器", "心脏起搏"],
        "恶性肿瘤": ["癌", "肿瘤", "恶性", "肉瘤", "转移"],
        "感染": ["感染", "炎症", "脓肿", "发热"],
        "出血倾向": ["出血", "凝血", "血友病", "抗凝"],
        "孕妇": ["妊娠", "孕妇", "怀孕"],
        "认知障碍": ["痴呆", "认知障碍", "阿尔茨海默"],
        "皮肤破损": ["皮肤破损", "溃疡", "开放性伤口", "褥疮"],
        "骨质疏松": ["骨质疏松", "骨量减少"],
        "关节脱位": ["脱位", "关节脱位"],
        "金属植入物": ["金属植入", "内固定", "钢钉", "钢板"],
    }

    def __init__(self, kb_loader: Optional[KnowledgeBaseLoader] = None):
        """初始化 NLP 抽取引擎

        Args:
            kb_loader: 知识库加载器实例，用于技术名称标准化
        """
        self._kb = kb_loader
        self._technique_patterns: List[Tuple[str, str, re.Pattern]] = []
        self._built = False

    def _ensure_built(self) -> None:
        """确保技术模式已构建"""
        if self._built:
            return

        if self._kb is not None and self._kb.is_loaded():
            # 从知识库构建技术名称模式
            for tech in self._kb.get_all_techniques():
                # 构建别名模式（优先匹配长名称避免短名称先匹配）
                all_names = [tech.canonical] + sorted(tech.aliases, key=len, reverse=True)
                for name in all_names:
                    if name.strip():
                        # 转义特殊字符
                        escaped = re.escape(name)
                        pattern = re.compile(escaped, re.IGNORECASE)
                        self._technique_patterns.append((tech.canonical, tech.id, pattern))
        else:
            # 使用默认内置技术词典
            self._build_default_techniques()

        self._built = True

    def _build_default_techniques(self) -> None:
        """构建默认技术词典（当无知识库时使用）"""
        default_techniques = [
            ("体外冲击波治疗", "tech_001", ["冲击波", "ESWT", "体外冲击波"]),
            ("超短波透热疗法", "tech_002", ["超短波", "USW"]),
            ("短波透热疗法", "tech_003", ["短波", "SW"]),
            ("微波治疗", "tech_004", ["微波", "MW"]),
            ("红外线治疗", "tech_005", ["红外线", "IR"]),
            ("激光治疗", "tech_006", ["激光", "LT"]),
            ("超声波治疗", "tech_007", ["超声波", "UST"]),
            ("磁疗", "tech_008", ["磁疗", "磁场", "MT"]),
            ("电刺激治疗", "tech_009", ["电刺激", "EMS", "NMES", "电疗"]),
            ("蜡疗", "tech_010", ["蜡疗", "石蜡"]),
            ("冷疗", "tech_011", ["冷疗", "冰敷", "冷敷"]),
            ("牵引治疗", "tech_012", ["牵引", "脊椎牵引"]),
            ("手法治疗", "tech_013", ["手法", "推拿", "按摩"]),
            ("运动疗法", "tech_014", ["运动疗法", "PT", "功能训练"]),
            ("作业治疗", "tech_015", ["作业治疗", "OT"]),
        ]

        for canonical, tech_id, aliases in default_techniques:
            all_names = [canonical] + sorted(aliases, key=len, reverse=True)
            for name in all_names:
                if name.strip():
                    pattern = re.compile(re.escape(name), re.IGNORECASE)
                    self._technique_patterns.append((canonical, tech_id, pattern))

    def extract_technique(self, text: str) -> List[TechniqueEntry]:
        """抽取理疗技术名称

        Args:
            text: 处方文本

        Returns:
            技术条目列表，按文本中出现顺序排列
        """
        self._ensure_built()

        if not text or not text.strip():
            return []

        # 找到所有匹配，按长度降序排列（优先匹配最长名称避免子串问题）
        matches: List[Tuple[str, str, str, int]] = []  # (canonical, tech_id, matched_text, position)

        text_lower = text.lower()
        for canonical, tech_id, pattern in self._technique_patterns:
            for match in pattern.finditer(text_lower):
                matches.append((canonical, tech_id, match.group(), match.start()))

        # 按匹配长度降序，然后按位置升序
        matches.sort(key=lambda x: (-len(x[2]), x[3]))

        # 去重：同一位置只保留最长匹配
        found: Dict[str, TechniqueEntry] = {}  # canonical -> entry
        used_positions: Set[int] = set()

        for canonical, tech_id, matched_text, pos in matches:
            # 检查是否与已使用位置重叠
            positions_used = False
            for used_pos in used_positions:
                if abs(pos - used_pos) < len(matched_text):
                    positions_used = True
                    break

            if positions_used:
                continue

            if canonical not in found:
                found[canonical] = TechniqueEntry(
                    canonical=canonical,
                    technique_id=tech_id,
                    original_text=matched_text,
                    confidence=0.9 if matched_text.lower() in canonical.lower() else 0.7
                )
                used_positions.add(pos)
            else:
                # 已存在，尝试合并原始文本（保留最长）
                existing = found[canonical]
                if len(matched_text) > len(existing.original_text):
                    existing.original_text = matched_text
                    used_positions.discard(pos)
                    used_positions.add(pos)

        # 按文本顺序排序
        result = list(found.values())
        result.sort(key=lambda e: text.lower().find(e.original_text.lower()) if e.original_text.lower() in text.lower() else 0)
        return result

    def extract_parameters(self, text: str, technique: Optional[str] = None) -> Dict[str, str]:
        """抽取技术参数

        Args:
            text: 处方文本
            technique: 技术名称（用于针对性提取），可选

        Returns:
            参数字典 {参数名: 值}
        """
        params: Dict[str, str] = {}

        # 针对特定技术的参数优先提取
        if technique:
            # 尝试提取与该技术相关的参数
            tech_lower = technique.lower()
            section = text  # 整体文本查找
        else:
            section = text

        for param_name, patterns in self.PARAM_PATTERNS.items():
            for pattern in patterns:
                match = re.search(pattern, section, re.IGNORECASE)
                if match:
                    # 如果有捕获组，优先使用完整的数值+单位
                    if match.lastindex and match.lastindex >= 2:
                        group2 = match.group(2)
                        # 只有时间参数且单位是小时/h时才保留单位（用于转换）
                        if param_name == "时间" and group2 in ("小时", "h"):
                            value = match.group(1) + match.group(2)
                        else:
                            value = match.group(1)
                    else:
                        value = match.group(1) if match.lastindex else match.group()
                    if param_name not in params or len(value) > len(params[param_name]):
                        params[param_name] = value

        # 后处理：标准化参数
        params = self._normalize_parameters(params)

        return params

    def _normalize_parameters(self, params: Dict[str, str]) -> Dict[str, str]:
        """标准化参数值"""
        normalized = {}

        for key, value in params.items():
            # 去除多余空格
            value = value.strip()
            # 标准化单位
            if key == "时间":
                # 统一为分钟
                if "h" in value.lower() or "小时" in value:
                    match = re.search(r"(\d+\.?\d*)", value)
                    if match:
                        hours = float(match.group(1))
                        normalized[key] = str(int(hours * 60))
                else:
                    normalized[key] = value
            else:
                normalized[key] = value

        return normalized

    def extract_timing(self, text: str) -> Optional[TimingEntry]:
        """抽取治疗阶段标注

        Args:
            text: 处方文本

        Returns:
            治疗阶段条目，若未找到则返回 None
        """
        timing_entries = []

        for phase, patterns in self.TIMING_PATTERNS.items():
            for pattern in patterns:
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    timing_entries.append(TimingEntry(
                        phase=phase,
                        original_text=match.group(),
                        confidence=0.9
                    ))

        if not timing_entries:
            return None

        # 返回第一个匹配（按急性期>恢复期>维持期优先级）
        phase_priority = {"acute": 0, "recovery": 1, "maintenance": 2}
        timing_entries.sort(key=lambda t: phase_priority.get(t.phase, 99))
        return timing_entries[0]

    def extract_diagnosis(self, text: str) -> List[DiagnosisEntry]:
        """抽取关联诊断

        Args:
            text: 处方文本

        Returns:
            诊断条目列表
        """
        diagnoses = []

        # 首先尝试从诊断关键词提取
        for keyword, conditions in self.DIAGNOSIS_KEYWORDS.items():
            for condition in conditions:
                pattern = re.escape(condition)
                match = re.search(pattern, text, re.IGNORECASE)
                if match:
                    diagnosis_name = self._expand_diagnosis_name(keyword)
                    entry = DiagnosisEntry(
                        name=diagnosis_name,
                        contraindication_id=self._get_contraindication_id(keyword),
                        original_text=match.group(),
                        confidence=0.8
                    )
                    diagnoses.append(entry)
                    break  # 每个关键词只匹配一次

        # 去重
        seen = set()
        unique = []
        for d in diagnoses:
            if d.name not in seen:
                seen.add(d.name)
                unique.append(d)

        return unique

    def _expand_diagnosis_name(self, keyword: str) -> str:
        """扩展诊断名称"""
        expansions = {
            "骨折": "骨折",
            "软组织损伤": "软组织损伤",
            "深静脉血栓": "深静脉血栓",
            "心血管支架": "心血管支架术后",
            "心脏起搏器": "心脏起搏器植入",
            "恶性肿瘤": "恶性肿瘤",
            "感染": "感染急性期",
            "出血倾向": "出血倾向",
            "孕妇": "孕妇腰腹部",
            "认知障碍": "认知障碍",
            "皮肤破损": "皮肤破损",
            "骨质疏松": "骨质疏松症",
            "关节脱位": "关节脱位未复位",
            "金属植入物": "金属植入物",
        }
        return expansions.get(keyword, keyword)

    def _get_contraindication_id(self, keyword: str) -> Optional[str]:
        """获取禁忌证ID"""
        mapping = {
            "骨折": "ci_001",
            "软组织损伤": "ci_003",
            "深静脉血栓": "ci_004",
            "心血管支架": "ci_005",
            "心脏起搏器": "ci_006",
            "恶性肿瘤": "ci_007",
            "感染": "ci_008",
            "出血倾向": "ci_009",
            "孕妇": "ci_010",
            "认知障碍": "ci_011",
            "皮肤破损": "ci_012",
            "骨质疏松": "ci_013",
            "关节脱位": "ci_014",
            "金属植入物": "ci_015",
        }
        return mapping.get(keyword)

    def extract_all(self, text: str) -> Dict[str, Any]:
        """一站式提取所有信息

        Args:
            text: 处方文本

        Returns:
            包含 techniques, parameters, timing, diagnoses 的字典
        """
        techniques = self.extract_technique(text)
        parameters = self.extract_parameters(text)
        timing = self.extract_timing(text)
        diagnoses = self.extract_diagnosis(text)

        return {
            "techniques": techniques,
            "parameters": parameters,
            "timing": timing,
            "diagnoses": diagnoses,
        }


# 便捷函数
def extract_from_text(text: str, kb_path: Optional[str] = None) -> Dict[str, Any]:
    """从文本提取处方信息（便捷函数）

    Args:
        text: 处方文本
        kb_path: 知识库路径（可选）

    Returns:
        结构化处方信息
    """
    kb = None
    if kb_path:
        kb = KnowledgeBaseLoader(kb_path)
        kb.load_yaml()

    extractor = PrescriptionNLPExtractor(kb)
    return extractor.extract_all(text)


if __name__ == "__main__":
    # 简单测试
    logging.basicConfig(level=logging.INFO)

    test_texts = [
        "患者左肱骨骨折急性期，行超短波治疗，剂量80W，时间20分钟",
        "诊断：右膝骨折术后4周，恢复期，行超声波治疗，强度1.5W/cm²，时间8分钟",
        "冲击波治疗，强度3.0bar，频率10Hz，2000次",
        "蜡疗，温度48°C，时间20分钟，配合运动疗法PT",
    ]

    extractor = PrescriptionNLPExtractor()

    print("=" * 60)
    print("NLP 抽取测试")
    print("=" * 60)

    for i, text in enumerate(test_texts, 1):
        print(f"\n【测试 {i}】")
        print(f"原文：{text}")
        result = extractor.extract_all(text)
        print(f"技术：{[t.canonical for t in result['techniques']]}")
        print(f"参数：{result['parameters']}")
        print(f"阶段：{result['timing'].phase if result['timing'] else '未识别'}")
        print(f"诊断：{[d.name for d in result['diagnoses']]}")
