# 快速开始指南

本文档帮助信息科工程师和康复科医师快速上手「康复处方安全卫士」。

## 环境准备

### 系统要求

- Python 3.9+
- Node.js 18+
- Windows / Linux / macOS 均可

### 安装 Python 引擎

```bash
cd rehab-prescription-safety-guardian/python
pip install -r requirements.txt
pip install -e .
```

### 安装 Node.js CLI

```bash
cd rehab-prescription-safety-guardian/cli
npm install
```

## 快速检查处方

### 场景一：单条处方即时检查

信息科工程师在收到临床反馈后，快速验证某条处方：

```bash
cd rehab-prescription-safety-guardian/python
python main.py --text "患者张某，左胫骨骨折术后8周，给予体外冲击波治疗"
```

**正常处方输出示例：**

```
============================================================
✅ 处方检查结果
============================================================
处方ID: AUTO_001
患者ID: AUTO_PATIENT
检查时间: 2026-04-26 10:30:00
🟢 风险等级: 低 (15分)

✅ 未发现违规项目
```

**高风险处方输出示例：**

```bash
python main.py --text "患者李某，右尺骨骨折后2周，行体外冲击波治疗"
```

```
============================================================
🔴 处方检查结果
============================================================
🟠 风险等级: 高 (78分)

【违规列表】(1 项)
  1. 🔴 [CRITICAL] 体外冲击波治疗 禁用于 骨折急性期
     技术: 体外冲击波治疗
     证据: 骨折后2周（急性期）
     规则: FORBIDDEN_TECHNIQUE_CONTRAINDICATION

【处置建议】
建议在骨折4周后（愈合期）再进行冲击波治疗，当前建议更换为超短波或红外线等安全技术
```

### 场景二：批量检查处方文件

信息科每日定时巡检处方数据：

```bash
cd rehab-prescription-safety-guardian/python
python main.py --file ../data/sample_prescriptions.json --output results.json --format json
```

### 场景三：批量检查整个目录

```bash
python main.py --batch-dir ./data --output ./reports --format html
```

生成 HTML 报表，便于科长查看。

### 场景四：生成 CSV 报告供二次分析

```bash
python main.py --batch-dir ./data --output analysis.csv --format csv
```

导出的 CSV 可用 Excel 打开，供信息科做统计分析。

## 使用 Node.js CLI

### 单条检查

```bash
cd rehab-prescription-safety-guardian/cli
npx ts-node src/index.ts check --text "患者张某，骨折愈合期，行超短波治疗"
```

### 批量检查

```bash
npx ts-node src/index.ts batch --dir ../data --output results/
```

### 查看知识库

```bash
# 列出所有禁忌规则
npx ts-node src/index.ts kb --list

# 校验知识库合法性
npx ts-node src/index.ts kb --validate

# 热重载知识库
npx ts-node src/index.ts kb --reload
```

## 启动 Web API 服务

康复科可接入内部系统，通过 API 实时检查：

```bash
npx ts-node src/index.ts serve --port 3000
```

### API 调用示例

```bash
# 单条检查
curl -X POST http://localhost:3000/check \
  -H "Content-Type: application/json" \
  -d '{"text": "患者张某，右膝关节炎，行超短波治疗"}'

# 批量检查
curl -X POST http://localhost:3000/check/batch \
  -H "Content-Type: application/json" \
  -d '{"files": ["data/sample1.json", "data/sample2.json"]}'
```

## 查看 HTML 可视化报表

1. 生成 HTML 报告：`python main.py --file data/sample.json --output report.html --format html`
2. 用浏览器打开 `templates/viewer.html`
3. 上传 `report.html` 即可查看可视化结果

## 常见操作一览

| 操作 | Python | Node.js CLI |
|------|--------|-------------|
| 单条检查 | `python main.py --text "..."` | `npx ts-node check --text "..."` |
| 文件检查 | `python main.py --file xx.json` | `npx ts-node check --file xx.json` |
| 批量检查 | `python main.py --batch-dir ./data` | `npx ts-node batch --dir ./data` |
| 知识库列表 | `python main.py --kb-path --list` | `npx ts-node kb --list` |
| 热重载 | `python main.py --reload-kb` | `npx ts-node kb --reload` |
| Web 服务 | - | `npx ts-node serve --port 3000` |

## 下一步

- 查看 [示例场景](./example_scenarios.md) 了解典型业务场景
- 查看 [输出格式](./output_formats.md) 了解各格式详情
- 编辑 `data/knowledge_base.yaml` 自定义禁忌规则