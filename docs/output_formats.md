# 输出格式说明

康复处方安全卫士支持四种输出格式，适用于不同使用场景。

## 格式总览

| 格式 | 适用场景 | 输出方式 |
|------|---------|---------|
| `cli` | 终端即时查看 | 彩色文字输出（默认） |
| `json` | 程序二次处理 | 结构化 JSON 文件 |
| `html` | 可视化报表 | 带样式 HTML 页面 |
| `csv` | 数据分析 | 表格 CSV 文件 |

---

## CLI 格式（默认）

直接在终端输出彩色文字，适合快速检查和调试。

### 输出结构

```
============================================================
[图标] 处方检查结果
============================================================
处方ID: [ID]
患者ID: [ID]
检查时间: [时间]
[颜色]风险等级: [等级] ([分数]分)[重置]

[可选：处置建议]

[可选：风险说明]

[可选：违规列表](N 项)
  N. [图标] [[严重程度]] [技术名称] [违规描述]
     技术: [技术名]
     证据: [证据]
     规则: [规则ID]
     [可选：禁忌证]

[可选：NLP 解析结果]
  识别技术: [技术列表]
  识别诊断: [诊断列表]
  识别阶段: [阶段]
```

### 严重程度图标

| 严重程度 | 图标 | 说明 |
|---------|------|------|
| critical | 🔴 | 极高风险，需立即修正 |
| high | 🟠 | 高风险，建议修正 |
| medium | 🟡 | 中风险，注意观察 |
| low | 🟢 | 低风险，可忽略 |

### 风险等级颜色

| 风险等级 | ANSI 颜色码 |
|---------|-------------|
| 极高 | `\033[91m` (红色) |
| 高 | `\033[33m` (黄色) |
| 中 | `\033[93m` (浅黄) |
| 低 | `\033[92m` (绿色) |

---

## JSON 格式

结构化输出，适合程序读取和二次处理。

### 文件结构

```json
{
  "report_info": {
    "generator": "康复处方安全卫士",
    "version": "1.0.0",
    "generated_at": "2026-04-26T10:30:00"
  },
  "summary": {
    "total_prescriptions": 7,
    "risk_distribution": {
      "极高": 2,
      "高": 1,
      "中": 1,
      "低": 3
    }
  },
  "results": [
    {
      "prescription_id": "normal_001",
      "patient_id": "P20260426001",
      "risk_level": "低",
      "risk_score": 15,
      "check_time": "2026-04-26T10:30:00",
      "violations": [],
      "recommendation": "处方安全，可执行",
      "explanation": "所有技术均适用于当前病情阶段",
      "metadata": {
        "nlp_techniques": ["超短波透热疗法", "红外线治疗", "运动疗法"],
        "nlp_diagnoses": ["左胫骨骨折术后"],
        "nlp_timing": "recovery"
      }
    },
    {
      "prescription_id": "high_risk_001",
      "patient_id": "P20260426006",
      "risk_level": "高",
      "risk_score": 78,
      "violations": [
        {
          "id": "V001",
          "technique_name": "体外冲击波治疗",
          "contraindication_id": "CONTRA_001",
          "contraindication_name": "骨折急性期",
          "severity": "critical",
          "violated_rule": "FORBIDDEN_TECHNIQUE_CONTRAINDICATION",
          "message": "体外冲击波治疗 禁用于 骨折急性期",
          "evidence": "骨折后2周（急性期）",
          "suggestion": "建议在骨折4周后进行冲击波治疗"
        }
      ],
      "recommendation": "存在禁忌证，建议修正处方",
      "explanation": "体外冲击波治疗在骨折急性期存在安全风险",
      "metadata": {
        "nlp_techniques": ["体外冲击波治疗", "超短波透热疗法"],
        "nlp_diagnoses": ["右尺骨骨折"],
        "nlp_timing": "acute"
      }
    }
  ]
}
```

### JSON 字段说明

| 字段 | 类型 | 说明 |
|------|------|------|
| `report_info` | object | 报告元信息 |
| `report_info.generator` | string | 生成器名称 |
| `report_info.version` | string | 版本号 |
| `report_info.generated_at` | string | 生成时间 |
| `summary` | object | 汇总信息（批量时） |
| `summary.total_prescriptions` | integer | 总处方数 |
| `summary.risk_distribution` | object | 风险分布统计 |
| `results` | array | 检查结果列表 |
| `results[].prescription_id` | string | 处方ID |
| `results[].patient_id` | string | 患者ID |
| `results[].risk_level` | string | 风险等级（极高/高/中/低） |
| `results[].risk_score` | integer | 风险评分（0-100） |
| `results[].violations` | array | 违规列表 |
| `results[].violations[].technique_name` | string | 违规技术名称 |
| `results[].violations[].contraindication_name` | string | 禁忌证名称 |
| `results[].violations[].severity` | string | 严重程度 |
| `results[].violations[].violated_rule` | string | 违反的规则ID |
| `results[].violations[].suggestion` | string | 处置建议 |
| `results[].recommendation` | string | 总体建议 |
| `results[].metadata` | object | NLP 解析结果 |

---

## HTML 格式

可视化报表，带风险色块和整改清单，可直接在浏览器打开或打印。

### 页面结构

```html
<!DOCTYPE html>
<html>
<head>
  <meta charset="UTF-8">
  <title>康复处方安全卫士 - 检查报告</title>
  <style>
    /* 风险颜色 */
    .risk-critical { background-color: #dc3545; }
    .risk-high { background-color: #fd7e14; }
    .risk-medium { background-color: #ffc107; }
    .risk-low { background-color: #28a745; }

    /* 报告样式 */
    .report { max-width: 1200px; margin: 0 auto; padding: 20px; }
    .summary { display: flex; gap: 20px; margin-bottom: 30px; }
    .risk-badge { padding: 10px 20px; border-radius: 5px; color: white; }
    .violation-item { border-left: 4px solid; padding: 15px; margin: 10px 0; }
    .suggestion-box { background: #f8f9fa; padding: 15px; border-radius: 5px; }
  </style>
</head>
<body>
  <div class="report">
    <h1>🛡️ 康复处方安全卫士 - 检查报告</h1>

    <div class="summary">
      <div class="risk-badge risk-high">高风险 (78分)</div>
      <div>处方ID: RX001</div>
      <div>患者ID: P20260426006</div>
      <div>检查时间: 2026-04-26 10:30:00</div>
    </div>

    <div class="violations">
      <h2>⚠️ 违规项目 (1项)</h2>

      <div class="violation-item risk-critical">
        <h3>🔴 [CRITICAL] 体外冲击波治疗 × 骨折急性期</h3>
        <p><strong>证据:</strong> 骨折后2周（急性期）</p>
        <p><strong>规则:</strong> FORBIDDEN_TECHNIQUE_CONTRAINDICATION</p>
        <div class="suggestion-box">
          <strong>处置建议:</strong>
          <p>骨折急性期（4周内）禁用体外冲击波治疗。建议更换为超短波或红外线。</p>
        </div>
      </div>
    </div>

    <button onclick="window.print()">🖨️ 打印报告</button>
  </div>
</body>
</html>
```

### HTML 页面功能

1. **风险色块**：不同风险等级用不同颜色标识
2. **违规列表**：可折叠详情，显示完整证据和建议
3. **整改清单**：清晰的处置建议，便于医师修正
4. **打印按钮**：一键打印，符合医院无纸化办公需求
5. **响应式布局**：支持桌面和移动端查看

---

## CSV 格式

表格形式，便于信息科用 Excel 二次分析或导入其他系统。

### 文件结构

```csv
处方ID,患者ID,风险等级,风险评分,违规数,主要违规技术,主要违规类型,严重程度,处置建议,检查时间
normal_001,P20260426001,低,15,0,,,,处方安全，2026-04-26T10:30:00
low_risk_001,P20260426004,中,45,2,超短波透热疗法,参数超界,medium,建议调整参数,2026-04-26T10:30:01
high_risk_001,P20260426006,高,78,1,体外冲击波治疗,禁忌证,critical,立即修正处方,2026-04-26T10:30:02
high_risk_002,P20260426007,极高,92,2,体外冲击波治疗,禁忌证+互斥,critical,立即修正处方,2026-04-26T10:30:03
```

### CSV 字段说明

| 字段 | 说明 |
|------|------|
| 处方ID | 唯一标识 |
| 患者ID | 患者标识 |
| 风险等级 | 极高/高/中/低 |
| 风险评分 | 0-100 分 |
| 违规数 | 违规项目总数 |
| 主要违规技术 | 最高风险违规涉及的技术 |
| 主要违规类型 | 禁忌证/参数超界/互斥/时间窗口 |
| 严重程度 | critical/high/medium/low |
| 处置建议 | 修正建议 |
| 检查时间 | 检查执行时间 |

### Excel 分析建议

1. **筛选高风险**：筛选「风险等级」为「极高」或「高」的行
2. **趋势分析**：按「检查时间」统计每日/每周风险分布
3. **科室对比**：如有多科室数据，可对比风险分布差异
4. **TOP 问题**：统计「主要违规技术」出现频率，针对性培训

---

## 格式选择建议

| 使用场景 | 推荐格式 | 原因 |
|---------|---------|------|
| 即时检查 | `cli` | 快速，无需额外操作 |
| 提交科主任 | `html` | 可视化，便于阅读 |
| 统计分析 | `csv` | 可用 Excel 处理 |
| 系统对接 | `json` | 程序友好，便于解析 |
| 打印存档 | `html` | 格式规范，支持打印 |
| 批量审查 | `html` + `csv` | 同时生成报表和分析数据 |