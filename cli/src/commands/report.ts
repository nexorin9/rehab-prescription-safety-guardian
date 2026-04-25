/**
 * 康复处方安全卫士 CLI - report 命令实现
 *
 * 综合报告生成命令：
 * - report --input: 从批量检查结果目录生成汇总报告
 * - report --output: 报告输出路径
 * - report --type: summary|detail 报告类型
 * - report --format: html|csv 导出格式
 */

import * as path from 'path';
import * as fs from 'fs';
import chalk from 'chalk';

interface ReportOptions {
  input: string;
  output?: string;
  type: 'summary' | 'detail';
  format: 'html' | 'csv';
  verbose?: boolean;
}

interface Violation {
  violation_type: string;
  technique_name: string;
  message: string;
  severity: string;
  evidence: string;
  violated_rule: string;
  contraindication_name?: string;
}

interface CheckResult {
  prescription_id: string;
  patient_id: string;
  prescription_text: string;
  check_time: string;
  violations: Violation[];
  risk_score: number;
  risk_level: string;
  risk_color: string;
  severity_breakdown: Record<string, number>;
  type_breakdown: Record<string, number>;
  recommendation: string;
  explanation: string;
  metadata: Record<string, unknown>;
}

interface FileResult {
  file: string;
  prescription_count: number;
  status: 'success' | 'error';
  error?: string;
  results: CheckResult[];
}

interface BatchReport {
  report_type: string;
  generated_at: string;
  total_prescriptions: number;
  total_files: number;
  summary: Record<string, number>;
  results: CheckResult[];
  file_results: FileResult[];
}

/**
 * 读取目录获取所有 JSON 文件（批量检查结果）
 */
function getResultFiles(dirPath: string): string[] {
  const files: string[] = [];
  const entries = fs.readdirSync(dirPath, { withFileTypes: true });

  for (const entry of entries) {
    const fullPath = path.join(dirPath, entry.name);
    if (entry.isFile() && entry.name.endsWith('.json')) {
      files.push(fullPath);
    } else if (entry.isDirectory()) {
      files.push(...getResultFiles(fullPath));
    }
  }

  return files.sort();
}

/**
 * 加载批量检查结果文件
 */
function loadBatchResults(filePath: string): BatchReport | null {
  try {
    const content = fs.readFileSync(filePath, 'utf-8');
    return JSON.parse(content) as BatchReport;
  } catch (error) {
    return null;
  }
}

/**
 * 合并多个批量检查结果
 */
function mergeBatchResults(reports: BatchReport[]): {
  mergedResults: CheckResult[];
  mergedSummary: Record<string, number>;
  totalFiles: number;
} {
  const mergedResults: CheckResult[] = [];
  const mergedSummary: Record<string, number> = {
    total: 0,
    files_processed: 0,
    files_success: 0,
    files_error: 0,
    extreme_risk_count: 0,
    high_risk_count: 0,
    medium_risk_count: 0,
    low_risk_count: 0,
    total_violations: 0,
  };

  for (const report of reports) {
    mergedSummary.files_processed++;
    if (report.file_results) {
      for (const fr of report.file_results) {
        if (fr.status === 'success') {
          mergedSummary.files_success++;
          mergedResults.push(...fr.results);
          for (const result of fr.results) {
            mergedSummary.total++;
            if (result.risk_level === '极高') mergedSummary.extreme_risk_count++;
            else if (result.risk_level === '高') mergedSummary.high_risk_count++;
            else if (result.risk_level === '中') mergedSummary.medium_risk_count++;
            else if (result.risk_level === '低') mergedSummary.low_risk_count++;
            mergedSummary.total_violations += result.violations.length;
          }
        } else {
          mergedSummary.files_error++;
        }
      }
    } else {
      // 没有 file_results，直接使用 results
      mergedSummary.files_success++;
      mergedResults.push(...report.results);
      for (const result of report.results) {
        mergedSummary.total++;
        if (result.risk_level === '极高') mergedSummary.extreme_risk_count++;
        else if (result.risk_level === '高') mergedSummary.high_risk_count++;
        else if (result.risk_level === '中') mergedSummary.medium_risk_count++;
        else if (result.risk_level === '低') mergedSummary.low_risk_count++;
        mergedSummary.total_violations += result.violations.length;
      }
    }
  }

  return { mergedResults, mergedSummary, totalFiles: reports.length };
}

/**
 * 生成汇总报告（CLI 格式）
 */
function printSummaryReport(
  summary: Record<string, number>,
  results: CheckResult[],
  totalFiles: number,
  verbose: boolean
): void {
  console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════'));
  console.log('📊 康复处方安全卫士 - 综合报告汇总');
  console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════'));

  console.log(chalk.white(`  数据来源: ${totalFiles} 个批量检查结果文件`));
  console.log(chalk.white(`  处方总数: ${summary.total}`));

  console.log(chalk.bold.cyan('───────────────────────────────────────────────────────────'));
  console.log(chalk.red(`  🔴 极高风险: ${summary.extreme_risk_count}`));
  console.log(chalk.keyword('orange')(`  🟠 高风险: ${summary.high_risk_count}`));
  console.log(chalk.yellow(`  🟡 中风险: ${summary.medium_risk_count}`));
  console.log(chalk.green(`  🟢 低风险: ${summary.low_risk_count}`));
  console.log(chalk.bold.cyan('───────────────────────────────────────────────────────────'));
  console.log(chalk.gray(`  违规总数: ${summary.total_violations}`));

  // 风险分布
  if (results.length > 0) {
    console.log(chalk.bold.cyan('\n【风险等级分布】'));
    const riskDistribution: Record<string, number> = {};
    for (const r of results) {
      riskDistribution[r.risk_level] = (riskDistribution[r.risk_level] || 0) + 1;
    }

    const maxCount = Math.max(...Object.values(riskDistribution), 1);
    for (const [level, count] of Object.entries(riskDistribution)) {
      const ratio = count / maxCount;
      const bar = '█'.repeat(Math.round(ratio * 20)) + '░'.repeat(20 - Math.round(ratio * 20));
      const color = level === '极高' ? chalk.red : level === '高' ? chalk.keyword('orange') : level === '中' ? chalk.yellow : chalk.green;
      console.log(`  ${color(level.padEnd(4))} ${bar} ${count} (${((count / results.length) * 100).toFixed(1)}%)`);
    }

    // 违规类型分布
    console.log(chalk.bold.cyan('\n【违规类型分布】'));
    const violationTypes: Record<string, number> = {};
    for (const r of results) {
      for (const v of r.violations) {
        violationTypes[v.violation_type] = (violationTypes[v.violation_type] || 0) + 1;
      }
    }

    const sortedViolations = Object.entries(violationTypes)
      .sort((a, b) => b[1] - a[1])
      .slice(0, 10);

    for (const [type, count] of sortedViolations) {
      console.log(chalk.gray(`    ${type}: ${count}`));
    }
  }

  // 高风险处方列表（verbose 模式）
  if (verbose) {
    const highRiskResults = results
      .filter((r) => r.risk_level === '极高' || r.risk_level === '高')
      .slice(0, 20);

    if (highRiskResults.length > 0) {
      console.log(chalk.bold.red('\n【高风险处方详情（前20条）】'));
      console.log(chalk.bold.red('═══════════════════════════════════════════════════════════'));

      for (const r of highRiskResults) {
        const riskIcon = r.risk_level === '极高' ? '🔴' : '🟠';
        console.log(`\n${riskIcon} ${chalk.bold(`[${r.prescription_id}]`)} ${chalk.gray(`患者: ${r.patient_id}`)}`);
        console.log(chalk.gray(`  处方: ${r.prescription_text.substring(0, 60)}${r.prescription_text.length > 60 ? '...' : ''}`));
        if (r.violations.length > 0) {
          console.log(chalk.red(`  违规: ${r.violations.length} 项`));
          r.violations.slice(0, 3).forEach((v) => {
            console.log(chalk.red(`    - [${v.severity.toUpperCase()}] ${v.message}`));
          });
        }
      }
    }
  }

  console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════\n'));
}

/**
 * 生成详细报告（CLI 格式）
 */
function printDetailReport(results: CheckResult[], limit: number = 100): void {
  console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════'));
  console.log('📋 康复处方安全卫士 - 详细检查结果');
  console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════'));

  const displayResults = results.slice(0, limit);

  for (let i = 0; i < displayResults.length; i++) {
    const r = displayResults[i];
    const riskIcon = r.risk_level === '极高' ? '🔴' : r.risk_level === '高' ? '🟠' : r.risk_level === '中' ? '🟡' : '🟢';
    const riskColor = r.risk_level === '极高' ? chalk.red : r.risk_level === '高' ? chalk.keyword('orange') : r.risk_level === '中' ? chalk.yellow : chalk.green;

    console.log(`\n${i + 1}. ${riskIcon} ${chalk.bold(`[${r.prescription_id}]`)} ${riskColor(r.risk_level)} (${r.risk_score}分)`);
    console.log(chalk.gray(`   患者: ${r.patient_id} | 时间: ${r.check_time}`));
    console.log(chalk.gray(`   处方: ${r.prescription_text.substring(0, 80)}${r.prescription_text.length > 80 ? '...' : ''}`));

    if (r.violations.length > 0) {
      console.log(chalk.red(`   违规 (${r.violations.length}项):`));
      for (const v of r.violations.slice(0, 5)) {
        console.log(chalk.red(`     - [${v.severity.toUpperCase()}] ${v.violation_type}: ${v.message}`));
      }
      if (r.violations.length > 5) {
        console.log(chalk.gray(`     ... 还有 ${r.violations.length - 5} 项违规`));
      }
    } else {
      console.log(chalk.green('   ✅ 无违规'));
    }
  }

  if (results.length > limit) {
    console.log(chalk.gray(`\n... 还有 ${results.length - limit} 条结果未显示`));
  }

  console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════\n'));
}

/**
 * 生成 HTML 报告
 */
function generateHTMLReport(
  summary: Record<string, number>,
  results: CheckResult[],
  reportType: 'summary' | 'detail',
  totalFiles: number
): string {
  const riskLevelColors: Record<string, string> = {
    '极高': '#dc2626',
    '高': '#f97316',
    '中': '#eab308',
    '低': '#22c55e',
  };

  const riskDistribution: Record<string, number> = {};
  for (const r of results) {
    riskDistribution[r.risk_level] = (riskDistribution[r.risk_level] || 0) + 1;
  }

  const rows = reportType === 'detail'
    ? results.slice(0, 500).map((r) => {
        const color = riskLevelColors[r.risk_level] || '#6b7280';
        const violationsList = r.violations
          .slice(0, 3)
          .map((v) => `[${v.severity.toUpperCase()}] ${v.message}`)
          .join('<br>');
        return `
          <tr>
            <td>${r.prescription_id}</td>
            <td>${r.patient_id}</td>
            <td style="color: ${color}; font-weight: bold;">${r.risk_level} (${r.risk_score}分)</td>
            <td>${r.violations.length}</td>
            <td>${violationsList}</td>
            <td>${r.check_time}</td>
          </tr>
        `;
      }).join('')
    : results.slice(0, 100).map((r) => {
        const color = riskLevelColors[r.risk_level] || '#6b7280';
        return `
          <tr>
            <td>${r.prescription_id}</td>
            <td>${r.patient_id}</td>
            <td style="color: ${color}; font-weight: bold;">${r.risk_level} (${r.risk_score}分)</td>
            <td>${r.violations.length}</td>
            <td>${r.check_time}</td>
          </tr>
        `;
      }).join('');

  return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>康复处方安全卫士 - 综合报告</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 40px; background: #f9fafb; }
    .container { max-width: 1400px; margin: 0 auto; background: white; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); padding: 30px; }
    h1 { color: #1f2937; border-bottom: 2px solid #3b82f6; padding-bottom: 10px; }
    h2 { color: #374151; margin-top: 30px; }
    .summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin: 20px 0; }
    .stat-card { background: #f3f4f6; padding: 15px; border-radius: 6px; text-align: center; }
    .stat-value { font-size: 2em; font-weight: bold; color: #1f2937; }
    .stat-label { color: #6b7280; font-size: 0.9em; }
    .stat-card.danger { background: #fef2f2; }
    .stat-card.danger .stat-value { color: #dc2626; }
    .stat-card.warning { background: #fffbeb; }
    .stat-card.warning .stat-value { color: #f97316; }
    .stat-card.success { background: #f0fdf4; }
    .stat-card.success .stat-value { color: #22c55e; }
    table { width: 100%; border-collapse: collapse; margin-top: 20px; font-size: 0.9em; }
    th { background: #3b82f6; color: white; padding: 10px; text-align: left; position: sticky; top: 0; }
    td { padding: 8px; border-bottom: 1px solid #e5e7eb; vertical-align: top; }
    tr:hover { background: #f9fafb; }
    .footer { margin-top: 30px; text-align: center; color: #6b7280; font-size: 0.85em; }
    .chart-container { margin: 20px 0; }
    .bar-chart { display: flex; align-items: flex-end; height: 150px; gap: 10px; padding: 10px; background: #f9fafb; border-radius: 6px; }
    .bar-item { flex: 1; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; }
    .bar { width: 100%; max-width: 60px; border-radius: 4px 4px 0 0; }
    .bar-label { margin-top: 5px; font-size: 0.8em; color: #6b7280; text-align: center; }
    @media print { body { background: white; } .container { box-shadow: none; } }
  </style>
</head>
<body>
  <div class="container">
    <h1>🛡️ 康复处方安全卫士 - 综合报告</h1>
    <p>生成时间: ${new Date().toLocaleString('zh-CN')}</p>
    <p>数据来源: ${totalFiles} 个批量检查结果文件 | 处方总数: ${summary.total}</p>

    <div class="summary">
      <div class="stat-card">
        <div class="stat-value">${summary.total}</div>
        <div class="stat-label">处方总数</div>
      </div>
      <div class="stat-card danger">
        <div class="stat-value">${summary.extreme_risk_count}</div>
        <div class="stat-label">极高风险</div>
      </div>
      <div class="stat-card warning">
        <div class="stat-value">${summary.high_risk_count}</div>
        <div class="stat-label">高风险</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">${summary.medium_risk_count}</div>
        <div class="stat-label">中风险</div>
      </div>
      <div class="stat-card success">
        <div class="stat-value">${summary.low_risk_count}</div>
        <div class="stat-label">低风险</div>
      </div>
      <div class="stat-card">
        <div class="stat-value">${summary.total_violations}</div>
        <div class="stat-label">违规总数</div>
      </div>
    </div>

    <div class="chart-container">
      <h3>风险等级分布</h3>
      <div class="bar-chart">
        ${Object.entries(riskDistribution).map(([level, count]) => {
          const color = riskLevelColors[level] || '#6b7280';
          const maxCount = Math.max(...Object.values(riskDistribution));
          const height = Math.round((count / maxCount) * 120);
          return `
            <div class="bar-item">
              <div class="bar" style="height: ${height}px; background: ${color};"></div>
              <div class="bar-label">${level}<br>${count}</div>
            </div>
          `;
        }).join('')}
      </div>
    </div>

    <h2>${reportType === 'detail' ? '📋 详细检查结果' : '📊 检查结果概览'}</h2>
    <table>
      <thead>
        <tr>
          <th>处方ID</th>
          <th>患者ID</th>
          <th>风险等级</th>
          <th>违规数</th>
          ${reportType === 'detail' ? '<th>违规详情</th>' : ''}
          <th>检查时间</th>
        </tr>
      </thead>
      <tbody>
        ${rows || '<tr><td colspan="6" style="text-align:center;">无数据</td></tr>'}
      </tbody>
    </table>
    ${results.length > (reportType === 'detail' ? 500 : 100) ? `<p style="color: #6b7280; margin-top: 10px;">... 还有 ${results.length - (reportType === 'detail' ? 500 : 100)} 条结果未显示</p>` : ''}

    <div class="footer">
      <p>康复处方安全卫士 v1.0.0 | 综合报告</p>
    </div>
  </div>
</body>
</html>`;
}

/**
 * 生成 CSV 导出（供信息科二次分析）
 */
function generateCSVExport(results: CheckResult[]): string {
  const lines: string[] = [];

  // 汇总表头
  lines.push('处方ID,患者ID,风险等级,风险评分,违规数,检查时间,处方摘要,推荐建议');

  for (const r of results) {
    const prescriptionText = r.prescription_text.replace(/"/g, '""');
    const recommendation = r.recommendation.replace(/"/g, '""');
    lines.push(
      `"${r.prescription_id}","${r.patient_id}","${r.risk_level}",${r.risk_score},${r.violations.length},"${r.check_time}","${prescriptionText.substring(0, 200)}","${recommendation}"`
    );
  }

  // 空行
  lines.push('');
  lines.push('');

  // 违规详情表头
  lines.push('处方ID,患者ID,风险等级,违规类型,技术名称,严重程度,违规消息,证据,违反规则,禁忌证名称');

  for (const r of results) {
    if (r.violations.length === 0) {
      lines.push(`"${r.prescription_id}","${r.patient_id}","${r.risk_level}",无违规,,,,,`);
    } else {
      for (const v of r.violations) {
        lines.push(
          `"${r.prescription_id}","${r.patient_id}","${r.risk_level}","${v.violation_type}","${v.technique_name}","${v.severity}","${v.message.replace(/"/g, '""')}","${v.evidence.replace(/"/g, '""')}","${v.violated_rule}","${v.contraindication_name || ''}"`
        );
      }
    }
  }

  return lines.join('\n');
}

/**
 * report 命令处理器
 */
export async function reportCommand(options: ReportOptions): Promise<number> {
  // 验证参数
  if (!options.input) {
    console.error(chalk.red('\n[错误] 必须指定 --input 参数（批量检查结果目录）'));
    console.error(chalk.yellow('[提示] 使用 --help 查看帮助'));
    return 1;
  }

  // 检查目录是否存在
  if (!fs.existsSync(options.input)) {
    console.error(chalk.red(`\n[错误] 目录不存在: ${options.input}`));
    return 1;
  }

  if (!fs.statSync(options.input).isDirectory()) {
    console.error(chalk.red(`\n[错误] 路径不是目录: ${options.input}`));
    return 1;
  }

  // 获取结果文件
  const files = getResultFiles(options.input);

  if (files.length === 0) {
    console.error(chalk.yellow('\n[警告] 目录中没有找到 JSON 结果文件'));
    console.error(chalk.yellow('[提示] 请先运行 batch 命令生成批量检查结果'));
    return 1;
  }

  console.log(chalk.cyan(`\n[信息] 找到 ${files.length} 个批量检查结果文件`));

  // 加载所有结果
  const reports: BatchReport[] = [];
  let loadFailed = 0;

  for (const file of files) {
    const report = loadBatchResults(file);
    if (report) {
      reports.push(report);
    } else {
      loadFailed++;
      if (options.verbose) {
        console.error(chalk.gray(`[警告] 无法加载文件: ${file}`));
      }
    }
  }

  if (reports.length === 0) {
    console.error(chalk.red('\n[错误] 无法加载任何有效的批量检查结果'));
    return 1;
  }

  if (loadFailed > 0) {
    console.log(chalk.yellow(`[警告] ${loadFailed} 个文件加载失败，已跳过`));
  }

  // 合并结果
  const { mergedResults, mergedSummary, totalFiles } = mergeBatchResults(reports);

  console.log(chalk.cyan(`[信息] 合并后处方总数: ${mergedSummary.total}`));

  // 生成报告
  if (options.format === 'html') {
    const htmlOutput = generateHTMLReport(mergedSummary, mergedResults, options.type, totalFiles);

    if (options.output) {
      fs.writeFileSync(options.output, htmlOutput, 'utf-8');
      console.log(chalk.green(`\n✅ HTML 报告已生成: ${options.output}`));
    } else {
      console.log(htmlOutput);
    }
  } else if (options.format === 'csv') {
    const csvOutput = generateCSVExport(mergedResults);

    if (options.output) {
      fs.writeFileSync(options.output, '\ufeff' + csvOutput, 'utf-8'); // BOM for Excel
      console.log(chalk.green(`\n✅ CSV 报告已生成: ${options.output}`));
      console.log(chalk.gray('[提示] 已添加 UTF-8 BOM，兼容 Excel'));
    } else {
      console.log(csvOutput);
    }
  } else {
    // 默认 CLI 输出
    if (options.type === 'detail') {
      printDetailReport(mergedResults);
    } else {
      printSummaryReport(mergedSummary, mergedResults, totalFiles, options.verbose || false);
    }
  }

  return 0;
}

export { ReportOptions };
