/**
 * 康复处方安全卫士 CLI - check 命令实现
 *
 * 单处方检查命令：
 * - 接受 --text 或 --file 参数
 * - 调用 Python 引擎进行处方安全检查
 * - 输出彩色 CLI 报告
 */

import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';
import chalk from 'chalk';

interface CheckOptions {
  text?: string;
  file?: string;
  format: string;
  host: string;
  port: string;
  verbose?: boolean;
  output?: string;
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

interface ReportResponse {
  report_type: string;
  generated_at: string;
  total_prescriptions: number;
  summary: Record<string, number>;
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
    // 检查 Python 源码目录
    const srcPath = getPythonSrcPath();
    if (!fs.existsSync(srcPath)) {
      return false;
    }
    // 检查核心模块
    const checkerPath = path.join(srcPath, 'prescription_checker.py');
    return fs.existsSync(checkerPath);
  } catch {
    return false;
  }
}

/**
 * 调用 Python 引擎检查处方
 * 使用 Python 模块直接调用，避免 CLI 日志干扰 JSON 输出
 */
async function callPythonEngine(
  options: CheckOptions
): Promise<ReportResponse | null> {
  return new Promise((resolve, reject) => {
    const projectRoot = path.resolve(__dirname, '../../..');
    // 使用正斜杠，Python 在 Windows 上能正确处理
    const pythonSrcPath = (path.join(projectRoot, 'python', 'src')).replace(/\\/g, '/');
    const kbPath = (path.join(projectRoot, 'data', 'knowledge_base.yaml')).replace(/\\/g, '/');

    // 构建 Python 代码来调用模块
    let pythonCode: string;

    if (options.text) {
      // 转义文本中的引号
      const escapedText = options.text.replace(/'/g, "'\\''");
      pythonCode = `
import sys
sys.path.insert(0, '${pythonSrcPath}')
from prescription_checker import PrescriptionChecker
import json

kb_path = '${kbPath}'
checker = PrescriptionChecker(kb_path=kb_path)
result = checker.check_prescription('${escapedText}')
report = {
    'report_type': 'rehab_prescription_safety_check',
    'generated_at': result.check_time,
    'total_prescriptions': 1,
    'summary': {
        'total': 1,
        'extreme_risk_count': 1 if result.risk_result.risk_level == '极高' else 0,
        'high_risk_count': 1 if result.risk_result.risk_level == '高' else 0,
        'medium_risk_count': 1 if result.risk_result.risk_level == '中' else 0,
        'low_risk_count': 1 if result.risk_result.risk_level == '低' else 0,
        'total_violations': len(result.violations)
    },
    'results': [result.to_dict()]
}
print(json.dumps(report, ensure_ascii=False, indent=2))
`;
    } else if (options.file) {
      const escapedFile = options.file.replace(/'/g, "'\\''");
      pythonCode = `
import sys
sys.path.insert(0, '${pythonSrcPath}')
from prescription_checker import PrescriptionChecker
import json

kb_path = '${kbPath}'
checker = PrescriptionChecker(kb_path=kb_path)
results = checker.check_from_file('${escapedFile}')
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
    } else {
      reject(new Error('必须指定 --text 或 --file'));
      return;
    }

    if (options.verbose) {
      console.error(chalk.gray('[DEBUG] 调用 Python 模块...'));
    }

    const child = spawn('python', ['-c', pythonCode], {
      cwd: projectRoot,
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
      reject(new Error(`无法启动 Python 引擎: ${error.message}`));
    });

    child.on('close', (code) => {
      if (code !== 0 && stderr) {
        if (options.verbose) {
          console.error(chalk.red(`[ERROR] Python stderr: ${stderr}`));
        }
      }

      if (stderr && !options.verbose) {
        // 过滤掉 INFO 日志，只保留错误
        const errorLines = stderr.split('\n').filter(line => line.startsWith('ERROR:') || line.startsWith('Traceback'));
        if (errorLines.length > 0) {
          console.error(chalk.red(errorLines.join('\n')));
        }
      }

      try {
        // 解析 JSON 输出
        const trimmed = stdout.trim();
        if (trimmed) {
          const report = JSON.parse(trimmed) as ReportResponse;
          resolve(report);
        } else {
          reject(new Error('Python 引擎未返回有效输出'));
        }
      } catch (error) {
        if (options.verbose) {
          console.error(chalk.red('[ERROR] 解析 JSON 失败'));
          console.error(chalk.gray('stdout:', stdout.substring(0, 500)));
        }
        reject(new Error('解析检查结果失败'));
      }
    });
  });
}

/**
 * 获取风险等级颜色
 */
function getRiskColor(level: string): chalk.Chalk {
  switch (level) {
    case '极高':
      return chalk.bgRed.white;
    case '高':
      return chalk.bgKeyword('orange');
    case '中':
      return chalk.bgYellow.black;
    case '低':
      return chalk.bgGreen.black;
    default:
      return chalk.bgGray.white;
  }
}

/**
 * 获取严重程度图标
 */
function getSeverityIcon(severity: string): string {
  switch (severity) {
    case 'critical':
      return '🔴';
    case 'high':
      return '🟠';
    case 'medium':
      return '🟡';
    case 'low':
      return '🟢';
    default:
      return '⚪';
  }
}

/**
 * 获取风险等级图标
 */
function getRiskIcon(level: string): string {
  switch (level) {
    case '极高':
      return '🔴';
    case '高':
      return '🟠';
    case '中':
      return '🟡';
    case '低':
      return '🟢';
    default:
      return '⚪';
  }
}

/**
 * 打印 CLI 格式的检查结果
 */
function printCLIResult(result: CheckResult, verbose: boolean = false): void {
  const riskIcon = getRiskIcon(result.risk_level);

  console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════'));
  console.log(`${riskIcon}  处方检查结果`);
  console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════'));

  console.log(chalk.white(`  处方ID: ${chalk.bold(result.prescription_id || '未知')}`));
  console.log(chalk.white(`  患者ID: ${chalk.bold(result.patient_id || '未知')}`));
  console.log(chalk.white(`  检查时间: ${result.check_time || new Date().toISOString()}`));

  // 风险等级 - 根据等级选择不同颜色
  const riskLevelStr = `风险等级: ${result.risk_level} (${result.risk_score}分)`;
  switch (result.risk_level) {
    case '极高':
      console.log(chalk.bgRed.white(`  ${riskLevelStr}`));
      break;
    case '高':
      console.log(chalk.bgKeyword('orange').white(`  ${riskLevelStr}`));
      break;
    case '中':
      console.log(chalk.bgYellow.black(`  ${riskLevelStr}`));
      break;
    case '低':
      console.log(chalk.bgGreen.black(`  ${riskLevelStr}`));
      break;
    default:
      console.log(chalk.bgGray.white(`  ${riskLevelStr}`));
  }

  // 处置建议
  if (result.recommendation) {
    console.log(chalk.bold('\n  【处置建议】'));
    console.log(chalk.cyan(`    ${result.recommendation}`));
  }

  // 风险说明
  if (verbose && result.explanation) {
    console.log(chalk.bold('\n  【风险说明】'));
    console.log(chalk.gray(`    ${result.explanation}`));
  }

  // 违规列表
  if (result.violations && result.violations.length > 0) {
    console.log(chalk.bold(`\n  【违规列表】(${result.violations.length} 项)`));

    result.violations.forEach((v, index) => {
      const icon = getSeverityIcon(v.severity);
      const severityColor = v.severity === 'critical'
        ? chalk.red
        : v.severity === 'high'
          ? chalk.keyword('orange')
          : v.severity === 'medium'
            ? chalk.yellow
            : chalk.green;

      console.log(chalk.white(`    ${index + 1}. ${icon} ${severityColor(`[${v.severity.toUpperCase()}]`)} ${v.message}`));

      if (verbose) {
        console.log(chalk.gray(`       技术: ${v.technique_name}`));
        console.log(chalk.gray(`       证据: ${v.evidence}`));
        console.log(chalk.gray(`       规则: ${v.violated_rule}`));
        if (v.contraindication_name) {
          console.log(chalk.gray(`       禁忌证: ${v.contraindication_name}`));
        }
      }
    });
  } else {
    console.log(chalk.green.bold('\n  ✅ 未发现违规项目'));
  }

  // NLP 解析结果
  if (verbose && result.metadata) {
    const techniques = result.metadata['nlp_techniques'] as string[] | undefined;
    const diagnoses = result.metadata['nlp_diagnoses'] as string[] | undefined;
    const timing = result.metadata['nlp_timing'] as string | undefined;

    if (techniques?.length || diagnoses?.length || timing) {
      console.log(chalk.bold('\n  【NLP 解析结果】'));

      if (techniques?.length) {
        console.log(chalk.gray(`    识别技术: ${techniques.join(', ')}`));
      }
      if (diagnoses?.length) {
        console.log(chalk.gray(`    识别诊断: ${diagnoses.join(', ')}`));
      }
      if (timing) {
        console.log(chalk.gray(`    识别阶段: ${timing}`));
      }
    }
  }

  console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════\n'));
}

/**
 * check 命令处理器
 */
export async function checkCommand(options: CheckOptions): Promise<number> {
  // 检查 Python 引擎
  if (!checkPythonEngine()) {
    console.error(chalk.red('\n[错误] Python 引擎未找到'));
    console.error(chalk.yellow('[提示] 请确保 python/main.py 存在'));
    return 1;
  }

  // 验证参数
  if (!options.text && !options.file) {
    console.error(chalk.red('\n[错误] 必须指定 --text 或 --file 参数'));
    console.error(chalk.yellow('[提示] 使用 --help 查看帮助'));
    return 1;
  }

  if (options.text && options.file) {
    console.error(chalk.red('\n[错误] --text 和 --file 不能同时使用'));
    return 1;
  }

  // 如果指定了文件，检查文件是否存在
  if (options.file && !fs.existsSync(options.file)) {
    console.error(chalk.red(`\n[错误] 文件不存在: ${options.file}`));
    return 1;
  }

  console.log(chalk.cyan('\n[信息] 正在调用处方安全检查引擎...'));

  try {
    const report = await callPythonEngine(options);

    if (!report || !report.results || report.results.length === 0) {
      console.error(chalk.red('\n[错误] 未返回有效结果'));
      return 1;
    }

    if (options.format === 'json') {
      // JSON 格式输出
      if (options.output) {
        fs.writeFileSync(options.output, JSON.stringify(report, null, 2), 'utf-8');
        console.log(chalk.green(`\n✅ 报告已生成: ${options.output}`));
      } else {
        console.log(JSON.stringify(report, null, 2));
      }
    } else {
      // CLI 格式输出（默认）
      for (const result of report.results) {
        printCLIResult(result, options.verbose || false);
      }

      // 汇总信息
      if (report.results.length > 1) {
        const summary = report.summary;
        console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════'));
        console.log('📊 批量检查汇总');
        console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════'));
        console.log(chalk.white(`  总处方数: ${summary['total'] || report.results.length}`));
        console.log(chalk.red(`  🔴 极高风险: ${summary['extreme_risk_count'] || 0}`));
        console.log(chalk.keyword('orange')(`  🟠 高风险: ${summary['high_risk_count'] || 0}`));
        console.log(chalk.yellow(`  🟡 中风险: ${summary['medium_risk_count'] || 0}`));
        console.log(chalk.green(`  🟢 低风险: ${summary['low_risk_count'] || 0}`));
        console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════\n'));
      }
    }

    return 0;
  } catch (error) {
    const errorMessage = error instanceof Error ? error.message : String(error);
    console.error(chalk.red(`\n[错误] 检查失败: ${errorMessage}`));

    if (options.verbose) {
      console.error(chalk.gray('[详细] 堆栈:', error));
    }

    return 1;
  }
}

export { CheckOptions, CheckResult, Violation, RiskResult, ReportResponse };
