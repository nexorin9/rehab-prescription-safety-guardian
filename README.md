# 康复处方安全卫士

对接 HIS 康复理疗处方，用「禁忌证×物理因子」互斥知识图谱和纯 NLP 语义分析，在处方提交前检测安全性风险（如骨折急性期开高频冲击波），输出 CLI 风险报告和 HTML 可视化报表，帮助康复科和临床药学规避可预防的安全事件。

## 核心功能

- **互斥知识图谱**：基于 YAML 的禁忌技术×禁忌证类型矩阵
- **NLP 语义分析**：自动抽取理疗技术名称、参数、治疗阶段
- **规则引擎**：检测单处方内部互斥、跨处方互斥、参数超界、时间窗口违规
- **风险评分**：多维度加权风险评分（低/中/高/极高）
- **多格式报告**：JSON/HTML/CSV 三种输出格式
- **知识库管理**：支持热重载、校验、查看

## 技术架构

```
rehab-prescription-safety-guardian/
├── python/                  # Python 核心引擎
│   ├── src/
│   │   ├── knowledge_base.py    # 知识图谱加载器
│   │   ├── knowledge_base_validator.py  # Schema 校验
│   │   ├── nlp_extractor.py     # NLP 抽取引擎
│   │   ├── synonym_dictionary.py # 同义词词典
│   │   ├── rules_engine.py      # 互斥规则匹配
│   │   ├── risk_scorer.py       # 风险评分器
│   │   ├── prescription.py      # 处方数据模型
│   │   ├── prescription_checker.py  # 顶层检查器
│   │   └── report_generator.py  # 报告生成器
│   └── tests/                 # 单元测试
├── cli/                     # TypeScript/Node.js CLI
│   ├── src/
│   │   ├── commands/         # CLI 命令
│   │   └── utils/           # 工具函数
│   └── tests/               # CLI 测试
├── templates/               # HTML 模板
│   ├── report_template.html
│   └── viewer.html
├── data/                    # 数据目录
│   ├── knowledge_base.yaml  # 禁忌知识图谱
│   ├── synonym_dictionary.yaml  # 同义词词典
│   └── sample_prescriptions.json  # 示例处方
└── docs/                   # 文档
```

## 安装步骤

### 环境要求

- Python 3.9+
- Node.js 18+

### 第一步：安装 Python 引擎

```bash
cd rehab-prescription-safety-guardian/python
pip install -r requirements.txt
pip install -e .  # 开发模式安装
```

### 第二步：安装 Node.js CLI

```bash
cd rehab-prescription-safety-guardian/cli
npm install
```

## 快速开始

### Python 引擎

```bash
# 单处方检查（直接命令行）
python main.py --text "患者张某，骨折术后4周，给予体外冲击波治疗"

# 指定输出格式（json/html/csv）
python main.py --text "患者张某，骨折术后4周，给予体外冲击波治疗" --format html --output result.html

# 文件批量检查
python main.py --file data/sample_prescriptions.json --output results.json --format json

# 批量检查整个目录
python main.py --batch-dir ./data --output ./results --format csv

# 知识库热重载（修改 knowledge_base.yaml 后无需重启）
python main.py --reload-kb
```

### Node.js CLI

```bash
# 单处方检查
npx ts-node src/index.ts check --text "患者张某，骨折术后4周，给予体外冲击波治疗"

# 指定输出格式
npx ts-node src/index.ts check --text "患者张某，骨折术后4周，给予体外冲击波治疗" --format html --output result.html

# 批量检查目录
npx ts-node src/index.ts batch --dir ../data --output results/

# 查看知识库所有禁忌规则
npx ts-node src/index.ts kb --list

# 校验知识库合法性
npx ts-node src/index.ts kb --validate

# 热重载知识库
npx ts-node src/index.ts kb --reload

# 生成汇总报告
npx ts-node src/index.ts report --input results/results.json --output report.csv --type summary
```

### 启动 Web API 服务

```bash
# 启动服务（默认端口 3000）
npx ts-node src/index.ts serve --port 3000

# API 端点
# POST /check          - 单处方检查
# POST /check/batch    - 批量检查
# GET  /knowledge-base - 获取知识库状态
```

### 示例处方

示例处方数据位于 `data/sample_prescriptions.json`，包含：

- **正常处方**（3条）：符合规范的康复理疗处方
- **低风险处方**（2条）：轻微参数偏离
- **高风险处方**（2条）：
  - 骨折急性期开冲击波
  - 超短波+短波叠加等禁忌组合

## 知识库编辑

禁忌知识图谱定义在 `data/knowledge_base.yaml`，可直接编辑 YAML 文件修改禁忌规则。

### 知识库结构

```yaml
contraindications:
  - id: CONTRA_001
    name: 骨折急性期
    description: 骨折后4周内
    severity: high

forbidden_pairs:
  - technique: 体外冲击波
    contraindications: [CONTRA_001, CONTRA_002]
    reason: 冲击波可能加重损伤

parameter_bounds:
  - technique: 体外冲击波
    parameter: 强度
    max_value: 4.0
    unit: bar

timing_windows:
  - technique: 体外冲击波
    contraindications: [CONTRA_001]
    window_days: 28
```

### 热重载知识库

修改 `knowledge_base.yaml` 后：

**Python 引擎：**
```bash
python main.py --reload-kb
```

**Node.js CLI：**
```bash
npx ts-node src/index.ts kb --reload
```

## 输出格式

### JSON 格式

结构化结果，便于程序二次处理：

```json
{
  "prescription_id": "RX001",
  "patient_id": "P001",
  "risk_level": "高",
  "risk_score": 78,
  "violations": [
    {
      "technique": "体外冲击波",
      "contraindication": "骨折急性期",
      "rule": "FORBIDDEN_PAIR",
      "severity": "high",
      "suggestion": "建议在骨折4周后进行冲击波治疗"
    }
  ]
}
```

### HTML 格式

可视化报表，带风险色块和整改清单，可直接在浏览器打开或打印。

### CSV 格式

表格形式，便于信息科二次分析或 Excel 处理。

## HTML 可视化工具

- **报告查看器** `templates/viewer.html`：上传 JSON 报告文件，展示风险评分、违规列表、整改建议
- **知识库管理** `templates/kb_manager.html`：查看、编辑、校验知识库规则

直接在浏览器打开这两个 HTML 文件即可使用，无需后端。

## 故障排除

### Python 引擎常见问题

**Q: pip install -e . 失败**
```bash
# 确保在 python/ 目录下
cd rehab-prescription-safety-guardian/python
pip install -r requirements.txt
```

**Q: 提示找不到模块**
```bash
# 重新安装
pip uninstall rehab-prescription-safety-guardian
pip install -e .
```

### Node.js CLI 常见问题

**Q: ts-node 找不到命令**
```bash
cd cli
npm install
npx ts-node src/index.ts check --help
```

**Q: serve 命令端口被占用**
```bash
# 使用其他端口
npx ts-node src/index.ts serve --port 8080
```

### 常见错误信息

| 错误信息 | 原因 | 解决方法 |
|---------|------|---------|
| `Knowledge base not found` | knowledge_base.yaml 不存在 | 检查 data/ 目录 |
| `Invalid YAML format` | YAML 格式错误 | 使用 yaml validator 校验 |
| `Python engine not found` | Python 未安装 | pip install -e . |

## 安装依赖

### Python 依赖

```bash
pip install -r python/requirements.txt
```

### Node.js 依赖

```bash
cd cli
npm install
```

## 许可证

MIT License

---

## 支持作者

如果您觉得这个项目对您有帮助，欢迎打赏支持！
Wechat:gdgdmp
![Buy Me a Coffee](buymeacoffee.png)

**Buy me a coffee (crypto)**

| 币种 | 地址 |
|------|------|
| BTC | `bc1qc0f5tv577z7yt59tw8sqaq3tey98xehy32frzd` |
| ETH / USDT | `0x3b7b6c47491e4778157f0756102f134d05070704` |
| SOL | `6Xuk373zc6x6XWcAAuqvbWW92zabJdCmN3CSwpsVM6sd` |
