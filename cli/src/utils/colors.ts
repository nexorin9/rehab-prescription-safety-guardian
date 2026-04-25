/**
 * 康复处方安全卫士 CLI - 颜色工具封装
 * 封装 chalk，提供统一颜色接口
 */

import chalk from 'chalk';

// 风险等级颜色
export const RiskColors = {
  extreme: chalk.bgRed.white,    // 极高风险
  high: chalk.bgKeyword('orange').white,  // 高风险
  medium: chalk.bgYellow.black,  // 中风险
  low: chalk.bgGreen.black,      // 低风险
  none: chalk.bgGray.white,      // 无风险/未知
} as const;

// 严重程度颜色
export const SeverityColors = {
  critical: chalk.red,
  high: chalk.keyword('orange'),
  medium: chalk.yellow,
  low: chalk.green,
  info: chalk.gray,
} as const;

// 语义颜色
export const SemanticColors = {
  success: chalk.green,
  warning: chalk.yellow,
  error: chalk.red,
  info: chalk.cyan,
  debug: chalk.gray,
  bold: chalk.bold,
  dim: chalk.dim,
} as const;

// 风险图标
export const RiskIcons = {
  extreme: '🔴',
  high: '🟠',
  medium: '🟡',
  low: '🟢',
  none: '⚪',
} as const;

// 严重程度图标
export const SeverityIcons = {
  critical: '🔴',
  high: '🟠',
  medium: '🟡',
  low: '🟢',
  info: '⚪',
} as const;

/**
 * 获取风险等级对应的颜色函数
 */
export function getRiskColor(level: string): chalk.Chalk {
  switch (level) {
    case '极高':
      return RiskColors.extreme;
    case '高':
      return RiskColors.high;
    case '中':
      return RiskColors.medium;
    case '低':
      return RiskColors.low;
    default:
      return RiskColors.none;
  }
}

/**
 * 获取风险等级对应的图标
 */
export function getRiskIcon(level: string): string {
  switch (level) {
    case '极高':
      return RiskIcons.extreme;
    case '高':
      return RiskIcons.high;
    case '中':
      return RiskIcons.medium;
    case '低':
      return RiskIcons.low;
    default:
      return RiskIcons.none;
  }
}

/**
 * 获取严重程度对应的颜色函数
 */
export function getSeverityColor(severity: string): chalk.Chalk {
  switch (severity) {
    case 'critical':
      return SeverityColors.critical;
    case 'high':
      return SeverityColors.high;
    case 'medium':
      return SeverityColors.medium;
    case 'low':
      return SeverityColors.low;
    default:
      return SeverityColors.info;
  }
}

/**
 * 获取严重程度对应的图标
 */
export function getSeverityIcon(severity: string): string {
  switch (severity) {
    case 'critical':
      return SeverityIcons.critical;
    case 'high':
      return SeverityIcons.high;
    case 'medium':
      return SeverityIcons.medium;
    case 'low':
      return SeverityIcons.low;
    default:
      return SeverityIcons.info;
  }
}

/**
 * 格式化带颜色的风险等级文本
 */
export function formatRiskLevel(level: string, score: number): string {
  const colorFn = getRiskColor(level);
  return colorFn(`风险等级: ${level} (${score}分)`);
}

/**
 * 格式化带颜色的严重程度标签
 */
export function formatSeverityLabel(severity: string): string {
  const colorFn = getSeverityColor(severity);
  const icon = getSeverityIcon(severity);
  return `${icon} ${colorFn(`[${severity.toUpperCase()}]`)}`;
}

export default {
  RiskColors,
  SeverityColors,
  SemanticColors,
  RiskIcons,
  SeverityIcons,
  getRiskColor,
  getRiskIcon,
  getSeverityColor,
  getSeverityIcon,
  formatRiskLevel,
  formatSeverityLabel,
};
