/**
 * 康复处方安全卫士 CLI - 格式化工具
 * 提供 CLI 输出格式化函数
 */

import chalk from 'chalk';
import { getRiskIcon, getSeverityIcon, getRiskColor, getSeverityColor } from './colors';

// 分隔线宽度
const DIVIDER_WIDTH = 65;

/**
 * 创建水平分隔线
 */
export function createDivider(char: string = '═', width: number = DIVIDER_WIDTH): string {
  return char.repeat(width);
}

/**
 * 创建带颜色的分隔线
 */
export function createColoredDivider(
  char: string = '═',
  width: number = DIVIDER_WIDTH,
  color: chalk.Chalk = chalk.bold.cyan
): string {
  return color(createDivider(char, width));
}

/**
 * 格式化标题框
 */
export function formatTitleBox(title: string, icon: string = ''): string {
  const prefix = icon ? `${icon}  ` : '';
  return `${createColoredDivider()}\n${prefix}${chalk.bold.cyan(title)}\n${createColoredDivider()}`;
}

/**
 * 格式化键值对行
 */
export function formatKeyValue(key: string, value: string, indent: number = 2): string {
  const prefix = ' '.repeat(indent);
  return `${prefix}${chalk.white(key)}: ${chalk.bold(value)}`;
}

/**
 * 格式化处方检查结果（CLI 风格）
 */
export function formatPrescriptionResult(result: {
  prescription_id: string;
  patient_id: string;
  check_time: string;
  risk_level: string;
  risk_score: number;
  violations: Array<{
    severity: string;
    message: string;
    technique_name?: string;
    evidence?: string;
    violated_rule?: string;
    contraindication_name?: string;
  }>;
  recommendation?: string;
  explanation?: string;
  metadata?: Record<string, unknown>;
}, verbose: boolean = false): string {
  const lines: string[] = [];
  const riskIcon = getRiskIcon(result.risk_level);

  // 标题
  lines.push(createColoredDivider());
  lines.push(`${chalk.bold.cyan(`${riskIcon}  处方检查结果`)}`);
  lines.push(createColoredDivider());

  // 基本信息
  lines.push(formatKeyValue('处方ID', result.prescription_id || '未知', 2));
  lines.push(formatKeyValue('患者ID', result.patient_id || '未知', 2));
  lines.push(formatKeyValue('检查时间', result.check_time || new Date().toISOString(), 2));

  // 风险等级
  const riskColorFn = getRiskColor(result.risk_level);
  lines.push(riskColorFn(`  风险等级: ${result.risk_level} (${result.risk_score}分)`));

  // 处置建议
  if (result.recommendation) {
    lines.push(`\n${chalk.bold('  【处置建议】')}`);
    lines.push(`    ${chalk.cyan(result.recommendation)}`);
  }

  // 风险说明（verbose 模式）
  if (verbose && result.explanation) {
    lines.push(`\n${chalk.bold('  【风险说明】')}`);
    lines.push(`    ${chalk.gray(result.explanation)}`);
  }

  // 违规列表
  if (result.violations && result.violations.length > 0) {
    lines.push(`\n${chalk.bold(`  【违规列表】(${result.violations.length} 项)`)}`);

    result.violations.forEach((v, index) => {
      const severityIcon = getSeverityIcon(v.severity);
      const severityColorFn = getSeverityColor(v.severity);
      lines.push(`    ${index + 1}. ${severityIcon} ${severityColorFn(`[${v.severity.toUpperCase()}]`)} ${v.message}`);

      if (verbose) {
        if (v.technique_name) {
          lines.push(`       ${chalk.gray(`技术: ${v.technique_name}`)}`);
        }
        if (v.evidence) {
          lines.push(`       ${chalk.gray(`证据: ${v.evidence}`)}`);
        }
        if (v.violated_rule) {
          lines.push(`       ${chalk.gray(`规则: ${v.violated_rule}`)}`);
        }
        if (v.contraindication_name) {
          lines.push(`       ${chalk.gray(`禁忌证: ${v.contraindication_name}`)}`);
        }
      }
    });
  } else {
    lines.push(chalk.green.bold('\n  ✅ 未发现违规项目'));
  }

  // NLP 解析结果（verbose 模式）
  if (verbose && result.metadata) {
    const techniques = result.metadata['nlp_techniques'] as string[] | undefined;
    const diagnoses = result.metadata['nlp_diagnoses'] as string[] | undefined;
    const timing = result.metadata['nlp_timing'] as string | undefined;

    if (techniques?.length || diagnoses?.length || timing) {
      lines.push(`\n${chalk.bold('  【NLP 解析结果】')}`);

      if (techniques?.length) {
        lines.push(`    ${chalk.gray(`识别技术: ${techniques.join(', ')}`)}`);
      }
      if (diagnoses?.length) {
        lines.push(`    ${chalk.gray(`识别诊断: ${diagnoses.join(', ')}`)}`);
      }
      if (timing) {
        lines.push(`    ${chalk.gray(`识别阶段: ${timing}`)}`);
      }
    }
  }

  lines.push(createColoredDivider());
  return lines.join('\n');
}

/**
 * 格式化批量检查汇总
 */
export function formatBatchSummary(summary: {
  total: number;
  extreme_risk_count: number;
  high_risk_count: number;
  medium_risk_count: number;
  low_risk_count: number;
  total_violations: number;
}): string {
  const lines: string[] = [];

  lines.push(createColoredDivider());
  lines.push(`${chalk.bold.cyan('📊 批量检查汇总')}`);
  lines.push(createColoredDivider());

  lines.push(formatKeyValue('总处方数', String(summary.total), 2));
  lines.push(`${chalk.red(`  🔴 极高风险: ${summary.extreme_risk_count || 0}`)}`);
  lines.push(`${chalk.keyword('orange')(`  🟠 高风险: ${summary.high_risk_count || 0}`)}`);
  lines.push(`${chalk.yellow(`  🟡 中风险: ${summary.medium_risk_count || 0}`)}`);
  lines.push(`${chalk.green(`  🟢 低风险: ${summary.low_risk_count || 0}`)}`);
  lines.push(formatKeyValue('总违规数', String(summary.total_violations), 2));

  lines.push(createColoredDivider());
  return lines.join('\n');
}

/**
 * 格式化进度条
 */
export function formatProgressBar(
  current: number,
  total: number,
  width: number = 30,
  showPercentage: boolean = true
): string {
  const percentage = Math.round((current / total) * 100);
  const filled = Math.round((current / total) * width);
  const empty = width - filled;

  const filledBar = '█'.repeat(filled);
  const emptyBar = '░'.repeat(empty);
  const progressStr = showPercentage ? ` ${percentage}%` : '';

  return `[${chalk.cyan(filledBar)}${chalk.gray(emptyBar)}]${progressStr} ${current}/${total}`;
}

/**
 * 格式化错误信息
 */
export function formatError(message: string, details?: string): string {
  const lines: string[] = [];
  lines.push(chalk.red(`\n[错误] ${message}`));

  if (details) {
    lines.push(chalk.gray(`[详细] ${details}`));
  }

  return lines.join('\n');
}

/**
 * 格式化成功信息
 */
export function formatSuccess(message: string): string {
  return chalk.green(`\n✅ ${message}`);
}

/**
 * 格式化警告信息
 */
export function formatWarning(message: string): string {
  return chalk.yellow(`\n⚠️  ${message}`);
}

/**
 * 格式化信息提示
 */
export function formatInfo(message: string): string {
  return chalk.cyan(`\nℹ️  ${message}`);
}

export default {
  createDivider,
  createColoredDivider,
  formatTitleBox,
  formatKeyValue,
  formatPrescriptionResult,
  formatBatchSummary,
  formatProgressBar,
  formatError,
  formatSuccess,
  formatWarning,
  formatInfo,
};
