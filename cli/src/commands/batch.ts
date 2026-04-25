/**
 * 康复处方安全卫士 CLI - batch 命令实现
 *
 * 批量检查命令：
 * - 接受 --dir 参数（目录路径）
 * - 读取目录内所有 JSON/CSV 文件
 * - 并发调用 Python 引擎进行处方安全检查
 * - 输出汇总报告
 */

import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';
import chalk from 'chalk';

interface BatchOptions {
  dir: string;
  output?: string;
  format: string;
  host: string;
  port: string;
  concurrency: number;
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

interface RiskResult {
  total_score: number;
  risk_level: string;
  recommendation: string;
  explanation: string;
  severity_breakdown: Record<string, number>;
  type_breakdown: Record<string, number>;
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

interface BatchReport {
  report_type: string;
  generated_at: string;
  total_prescriptions: number;
  total_files: number;
  summary: Record<string, number>;
  results: CheckResult[];
  file_results: FileResult[];
}

interface FileResult {
  file: string;
  prescription_count: number;
  status: 'success' | 'error';
  error?: string;
  results: CheckResult[];
}

/**
 * 获取 Python 引擎路径
 */
function getPythonEnginePath(): string {
  const projectRoot = path.resolve(__dirname, '../../..');
  return path.join(projectRoot, 'python', 'main.py');
}

/**
 * 获取 Python 源码目录
 */
function getPythonSrcPath(): string {
  const projectRoot = path.resolve(__dirname, '../../..');
  return path.join(projectRoot, 'python', 'src');
}

/**
 * 检查 Python 引擎是否存在
 */
function checkPythonEngine(): boolean {
  try {
    const srcPath = getPythonSrcPath();
    if (!fs.existsSync(srcPath)) {
      return false;
    }
    const checkerPath = path.join(srcPath, 'prescription_checker.py');
    return fs.existsSync(checkerPath);
  } catch {
    return false;
  }
}

/**
 * 读取目录获取所有 JSON/CSV 文件
 */
function getFilesFromDir(dirPath: string): string[] {
  const files: string[] = [];
  const entries = fs.readdirSync(dirPath, { withFileTypes: true });

  for (const entry of entries) {
    const fullPath = path.join(dirPath, entry.name);
    if (entry.isFile()) {
      const ext = path.extname(entry.name).toLowerCase();
      if (ext === '.json' || ext === '.csv') {
        files.push(fullPath);
      }
    } else if (entry.isDirectory()) {
      // 递归处理子目录
      files.push(...getFilesFromDir(fullPath));
    }
  }

  return files.sort();
}

/**
 * 处理单个文件
 */
async function processFile(
  filePath: string,
  pythonSrcPath: string,
  kbPath: string,
  verbose: boolean
): Promise<FileResult> {
  return new Promise((resolve) => {
    const pythonCode = `
import sys
sys.path.insert(0, '${pythonSrcPath.replace(/\\/g, '\\\\')}')
from prescription_checker import PrescriptionChecker
import json

kb_path = '${kbPath.replace(/\\/g, '\\\\')}'
checker = PrescriptionChecker(kb_path=kb_path)
results = checker.check_from_file('${filePath.replace(/\\/g, '\\\\')}')
report = {
    'report_type': 'rehab_prescription_safety_check',
    'generated_at': results[0].check_time if results else '',
    'total_prescriptions': len(results),
    'summary': {
        'total': len(results),
        'extreme_risk_count': sum(1 for r in results if r.risk_result.risk_level == '极高'),
        'high_risk_count': sum(1 for r in results if r.risk_result.risk_level == '高'),
        'medium_risk_count': sum(1 for r in results if r.risk_result.risk_level == '中'),
        'low_risk_count': sum(1 for r in results if r.risk_result.risk_level == '低'),
        'total_violations': sum(len(r.violations) for r in results)
    },
    'results': [r.to_dict() for r in results]
}
print(json.dumps(report, ensure_ascii=False, indent=2))
`;

    if (verbose) {
      console.error(chalk.gray(`[DEBUG] 处理文件: ${filePath}`));
    }

    const child = spawn('python', ['-c', pythonCode], {
      stdio: ['pipe', 'pipe', 'pipe'],
      env: { ...process.env, PYTHONIOENCODING: 'utf-8' },
    });

    let stdout = '';
    let stderr = '';

    child.stdout?.on('data', (data: Buffer) => {
      stdout += data.toString();
    });

    child.stderr?.on('data', (data: Buffer) => {
      stderr += data.toString();
    });

    child.on('error', (error) => {
      resolve({
        file: filePath,
        prescription_count: 0,
        status: 'error',
        error: `无法启动 Python 引擎: ${error.message}`,
        results: [],
      });
    });

    child.on('close', (code) => {
      if (code !== 0 && stderr) {
        if (verbose) {
          console.error(chalk.red(`[ERROR] Python stderr: ${stderr}`));
        }
      }

      try {
        const trimmed = stdout.trim();
        if (trimmed) {
          const report = JSON.parse(trimmed) as BatchReport;
          resolve({
            file: filePath,
            prescription_count: report.total_prescriptions,
            status: 'success',
            results: report.results,
          });
        } else {
          resolve({
            file: filePath,
            prescription_count: 0,
            status: 'error',
            error: 'Python 引擎未返回有效输出',
            results: [],
          });
        }
      } catch (error) {
        resolve({
          file: filePath,
          prescription_count: 0,
          status: 'error',
          error: `解析结果失败: ${error instanceof Error ? error.message : String(error)}`,
          results: [],
        });
      }
    });
  });
}

/**
 * 并发控制包装器
 */
async function runWithConcurrency<T, R>(
  items: T[],
  concurrency: number,
  processor: (item: T) => Promise<R>
): Promise<R[]> {
  const results: R[] = [];
  const executing: Promise<void>[] = [];

  for (const item of items) {
    const promise = processor(item).then((result) => {
      results.push(result);
    });

    executing.push(promise);

    if (executing.length >= concurrency) {
      await Promise.race(executing);
      // 移除已完成的
      const completedIdx = executing.findIndex(
        (p) => (p as Promise<void> & { settled?: boolean }).settled
      );
      if (completedIdx !== -1) {
        executing.splice(completedIdx, 1);
      }
    }
  }

  await Promise.all(executing);
  return results;
}

/**
 * 绘制进度条
 */
function drawProgressBar(
  current: number,
  total: number,
  width: number = 40
): string {
  const ratio = Math.min(current / total, 1);
  const filled = Math.round(ratio * width);
  const empty = width - filled;

  const bar = '█'.repeat(filled) + '░'.repeat(empty);
  const percent = Math.round(ratio * 100);

  return `[${bar}] ${percent}% (${current}/${total})`;
}

/**
 * 生成汇总报告
 */
function generateSummary(fileResults: FileResult[]): Record<string, number> {
  const summary: Record<string, number> = {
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

  for (const fr of fileResults) {
    if (fr.status === 'success') {
      summary.files_success++;
      for (const result of fr.results) {
        summary.total++;
        if (result.risk_level === '极高') summary.extreme_risk_count++;
        else if (result.risk_level === '高') summary.high_risk_count++;
        else if (result.risk_level === '中') summary.medium_risk_count++;
        else if (result.risk_level === '低') summary.low_risk_count++;
        summary.total_violations += result.violations.length;
      }
    } else {
      summary.files_error++;
    }
    summary.files_processed++;
  }

  return summary;
}

/**
 * 打印 CLI 格式的汇总报告
 */
function printCLISummary(
  summary: Record<string, number>,
  fileResults: FileResult[],
  verbose: boolean
): void {
  console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════'));
  console.log('📊 批量检查汇总报告');
  console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════'));

  console.log(chalk.white(`  处理文件数: ${summary.files_processed}`));
  console.log(chalk.green(`  成功: ${summary.files_success}`));
  if (summary.files_error > 0) {
    console.log(chalk.red(`  失败: ${summary.files_error}`));
  }

  console.log(chalk.bold.cyan('───────────────────────────────────────────────────────────'));
  console.log(chalk.white(`  处方总数: ${summary.total}`));
  console.log(chalk.red(`  🔴 极高风险: ${summary.extreme_risk_count}`));
  console.log(chalk.keyword('orange')(`  🟠 高风险: ${summary.high_risk_count}`));
  console.log(chalk.yellow(`  🟡 中风险: ${summary.medium_risk_count}`));
  console.log(chalk.green(`  🟢 低风险: ${summary.low_risk_count}`));
  console.log(chalk.bold.cyan('───────────────────────────────────────────────────────────'));
  console.log(chalk.gray(`  违规总数: ${summary.total_violations}`));

  if (verbose) {
    console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════'));
    console.log('📁 文件处理详情');
    console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════'));

    for (const fr of fileResults) {
      if (fr.status === 'success') {
        const highRiskCount = fr.results.filter(
          (r) => r.risk_level === '极高' || r.risk_level === '高'
        ).length;
        console.log(
          chalk.green(`  ✅ ${path.basename(fr.file)}`) +
            chalk.gray(` - ${fr.prescription_count} 条处方`) +
            (highRiskCount > 0 ? chalk.red(` (${highRiskCount} 高风险)`) : '')
        );
      } else {
        console.log(
          chalk.red(`  ❌ ${path.basename(fr.file)}`) +
            chalk.gray(` - ${fr.error || '未知错误'}`)
        );
      }
    }
  }

  // 高风险处方详情
  const highRiskResults = fileResults
    .flatMap((fr) => fr.results)
    .filter((r) => r.risk_level === '极高' || r.risk_level === '高');

  if (highRiskResults.length > 0) {
    console.log(chalk.bold.red('\n⚠️  高风险处方详情'));
    console.log(chalk.bold.red('═══════════════════════════════════════════════════════════'));

    highRiskResults.slice(0, 10).forEach((r, idx) => {
      const riskIcon = r.risk_level === '极高' ? '🔴' : '🟠';
      console.log(
        `\n${riskIcon} ${chalk.bold(`[${r.prescription_id}]`)} ${chalk.gray(`患者: ${r.patient_id}`)}`
      );
      console.log(chalk.gray(`  处方: ${r.prescription_text.substring(0, 60)}${r.prescription_text.length > 60 ? '...' : ''}`));
      if (r.violations.length > 0) {
        console.log(chalk.red(`  违规: ${r.violations.length} 项`));
        r.violations.slice(0, 3).forEach((v) => {
          console.log(chalk.red(`    - [${v.severity.toUpperCase()}] ${v.message}`));
        });
      }
    });

    if (highRiskResults.length > 10) {
      console.log(chalk.gray(`\n  ... 还有 ${highRiskResults.length - 10} 条高风险处方`));
    }
  }

  console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════\n'));
}

/**
 * 生成 HTML 报告
 */
function generateHTMLReport(batchReport: BatchReport): string {
  const { summary, results, generated_at } = batchReport;

  const riskLevelColors: Record<string, string> = {
    '极高': '#dc2626',
    '高': '#f97316',
    '中': '#eab308',
    '低': '#22c55e',
  };

  const rows = results
    .map((r) => {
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
    })
    .join('');

  return `<!DOCTYPE html>
<html lang="zh-CN">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>康复处方安全卫士 - 批量检查报告</title>
  <style>
    body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; margin: 40px; background: #f9fafb; }
    .container { max-width: 1200px; margin: 0 auto; background: white; border-radius: 8px; box-shadow: 0 1px 3px rgba(0,0,0,0.1); padding: 30px; }
    h1 { color: #1f2937; border-bottom: 2px solid #3b82f6; padding-bottom: 10px; }
    .summary { display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 15px; margin: 20px 0; }
    .stat-card { background: #f3f4f6; padding: 15px; border-radius: 6px; text-align: center; }
    .stat-value { font-size: 2em; font-weight: bold; color: #1f2937; }
    .stat-label { color: #6b7280; font-size: 0.9em; }
    .stat-card.danger { background: #fef2f2; }
    .stat-card.danger .stat-value { color: #dc2626; }
    .stat-card.warning { background: #fffbeb; }
    .stat-card.warning .stat-value { color: #f97316; }
    table { width: 100%; border-collapse: collapse; margin-top: 20px; }
    th { background: #3b82f6; color: white; padding: 12px; text-align: left; }
    td { padding: 10px; border-bottom: 1px solid #e5e7eb; }
    tr:hover { background: #f9fafb; }
    .footer { margin-top: 30px; text-align: center; color: #6b7280; font-size: 0.85em; }
    @media print { body { background: white; } .container { box-shadow: none; } }
  </style>
</head>
<body>
  <div class="container">
    <h1>🛡️ 康复处方安全卫士 - 批量检查报告</h1>
    <p>生成时间: ${generated_at}</p>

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
        <div class="stat-value">${summary.total_violations}</div>
        <div class="stat-label">违规总数</div>
      </div>
    </div>

    <h2>📋 检查结果列表</h2>
    <table>
      <thead>
        <tr>
          <th>处方ID</th>
          <th>患者ID</th>
          <th>风险等级</th>
          <th>违规数</th>
          <th>检查时间</th>
        </tr>
      </thead>
      <tbody>
        ${rows || '<tr><td colspan="5" style="text-align:center;">无数据</td></tr>'}
      </tbody>
    </table>

    <div class="footer">
      <p>康复处方安全卫士 v1.0.0 | 批量检查报告</p>
    </div>
  </div>
</body>
</html>`;
}

/**
 * 生成 CSV 报告
 */
function generateCSVReport(results: CheckResult[]): string {
  const header = '处方ID,患者ID,风险等级,风险评分,违规数,检查时间,处方摘要';
  const rows = results.map((r) => {
    const prescriptionText = r.prescription_text.replace(/"/g, '""').substring(0, 100);
    return `"${r.prescription_id}","${r.patient_id}","${r.risk_level}",${r.risk_score},${r.violations.length},"${r.check_time}","${prescriptionText}"`;
  });
  return [header, ...rows].join('\n');
}

/**
 * batch 命令处理器
 */
export async function batchCommand(options: BatchOptions): Promise<number> {
  // 检查 Python 引擎
  if (!checkPythonEngine()) {
    console.error(chalk.red('\n[错误] Python 引擎未找到'));
    console.error(chalk.yellow('[提示] 请确保 python/main.py 存在'));
    return 1;
  }

  // 验证参数
  if (!options.dir) {
    console.error(chalk.red('\n[错误] 必须指定 --dir 参数'));
    console.error(chalk.yellow('[提示] 使用 --help 查看帮助'));
    return 1;
  }

  // 检查目录是否存在
  if (!fs.existsSync(options.dir)) {
    console.error(chalk.red(`\n[错误] 目录不存在: ${options.dir}`));
    return 1;
  }

  if (!fs.statSync(options.dir).isDirectory()) {
    console.error(chalk.red(`\n[错误] 路径不是目录: ${options.dir}`));
    return 1;
  }

  // 获取文件列表
  const files = getFilesFromDir(options.dir);

  if (files.length === 0) {
    console.error(chalk.yellow('\n[警告] 目录中没有找到 JSON 或 CSV 文件'));
    return 1;
  }

  const projectRoot = path.resolve(__dirname, '../../..');
  const pythonSrcPath = (path.join(projectRoot, 'python', 'src')).replace(/\\/g, '/');
  const kbPath = (path.join(projectRoot, 'data', 'knowledge_base.yaml')).replace(/\\/g, '/');

  console.log(chalk.cyan(`\n[信息] 找到 ${files.length} 个文件`));
  console.log(chalk.cyan(`[信息] 并发数: ${options.concurrency}`));

  // 进度显示
  const progressBarWidth = 40;
  let completedFiles = 0;
  const fileResults: FileResult[] = [];

  // 创建进度更新函数
  const updateProgress = () => {
    completedFiles++;
    const progress = drawProgressBar(completedFiles, files.length, progressBarWidth);
    process.stdout.write(`\r${chalk.cyan('[进度]')} ${progress}`);
    if (completedFiles === files.length) {
      process.stdout.write('\n');
    }
  };

  console.log(chalk.cyan('\n[信息] 开始批量检查...\n'));

  // 使用 Promise.all 并发处理，带并发控制
  const concurrency = Math.min(options.concurrency, files.length);
  const chunks: string[][] = [];

  for (let i = 0; i < files.length; i += concurrency) {
    chunks.push(files.slice(i, i + concurrency));
  }

  for (const chunk of chunks) {
    const chunkResults = await Promise.all(
      chunk.map((file) =>
        processFile(file, pythonSrcPath, kbPath, options.verbose || false).then(
          (result) => {
            updateProgress();
            return result;
          }
        )
      )
    );
    fileResults.push(...chunkResults);
  }

  // 生成汇总
  const summary = generateSummary(fileResults);

  // 收集所有检查结果
  const allResults = fileResults.flatMap((fr) => fr.results);

  // 生成报告对象
  const batchReport: BatchReport = {
    report_type: 'rehab_prescription_batch_check',
    generated_at: new Date().toISOString(),
    total_prescriptions: summary.total,
    total_files: files.length,
    summary,
    results: allResults,
    file_results: fileResults,
  };

  // 根据格式输出
  if (options.format === 'json' || options.format === 'all') {
    if (options.output) {
      const outputPath =
        options.format === 'all'
          ? path.join(options.output, 'batch_report.json')
          : options.output;
      fs.writeFileSync(outputPath, JSON.stringify(batchReport, null, 2), 'utf-8');
      console.log(chalk.green(`\n✅ JSON 报告已生成: ${outputPath}`));
    } else {
      console.log(JSON.stringify(batchReport, null, 2));
    }
  }

  if (options.format === 'html' || options.format === 'all') {
    const htmlOutput = generateHTMLReport(batchReport);
    if (options.output) {
      const outputPath =
        options.format === 'all'
          ? path.join(options.output, 'batch_report.html')
          : options.output;
      fs.writeFileSync(outputPath, htmlOutput, 'utf-8');
      console.log(chalk.green(`✅ HTML 报告已生成: ${outputPath}`));
    } else {
      console.log(htmlOutput);
    }
  }

  if (options.format === 'csv' || options.format === 'all') {
    const csvOutput = generateCSVReport(allResults);
    if (options.output) {
      const outputPath =
        options.format === 'all'
          ? path.join(options.output, 'batch_report.csv')
          : options.output;
      fs.writeFileSync(outputPath, csvOutput, 'utf-8');
      console.log(chalk.green(`✅ CSV 报告已生成: ${outputPath}`));
    } else {
      console.log(csvOutput);
    }
  }

  // 默认输出 CLI 汇总
  if (options.format === 'cli' || options.format === 'all') {
    printCLISummary(summary, fileResults, options.verbose || false);
  }

  // 返回退出码
  if (summary.files_error > 0 || summary.extreme_risk_count > 0 || summary.high_risk_count > 0) {
    return 1;
  }

  return 0;
}

export { BatchOptions, BatchReport, FileResult };
