/**
 * 康复处方安全卫士 CLI - kb 命令实现
 *
 * 知识库管理命令：
 * - kb list: 列出所有禁忌规则
 * - kb validate: 校验知识库合法性
 * - kb reload: 热重载知识库
 */

import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';
import chalk from 'chalk';

interface KbListOptions {
  format: 'table' | 'json';
  verbose?: boolean;
}

interface KbValidateOptions {
  verbose?: boolean;
}

interface KbReloadOptions {
  verbose?: boolean;
}

interface KnowledgeBaseStats {
  techniques: number;
  contraindications: number;
  forbidden_pairs: number;
  cross_forbidden_pairs: number;
  parameter_bounds: number;
  timing_windows: number;
}

interface ForbiddenRule {
  technique_id: string;
  technique_name: string;
  contraindication_ids: string[];
  contraindication_names: string[];
  reason: string;
  severity: string;
}

interface CrossForbiddenRule {
  techniques: string[];
  reason: string;
  severity: string;
  condition: string;
}

interface KbListResult {
  stats: KnowledgeBaseStats;
  forbidden_rules: ForbiddenRule[];
  cross_forbidden_rules: CrossForbiddenRule[];
}

/**
 * 获取 Python 源码目录
 */
function getPythonSrcPath(): string {
  const projectRoot = path.resolve(__dirname, '../../..');
  return path.join(projectRoot, 'python', 'src');
}

/**
 * 获取知识库路径
 */
function getKbPath(): string {
  const projectRoot = path.resolve(__dirname, '../../..');
  return path.join(projectRoot, 'data', 'knowledge_base.yaml');
}

/**
 * 检查知识库文件是否存在
 */
function checkKbExists(): boolean {
  const kbPath = getKbPath();
  return fs.existsSync(kbPath);
}

/**
 * 调用 Python 引擎执行知识库操作
 */
async function callPythonKbOperation(
  operation: 'list' | 'validate' | 'reload',
  options: { verbose?: boolean } = {}
): Promise<{ success: boolean; data?: unknown; error?: string }> {
  return new Promise((resolve) => {
    const projectRoot = path.resolve(__dirname, '../../..');
    const pythonSrcPath = (path.join(projectRoot, 'python', 'src')).replace(/\\/g, '/');
    const kbPath = (getKbPath()).replace(/\\/g, '/');

    let pythonCode: string;

    if (operation === 'list') {
      pythonCode = `
import sys
sys.path.insert(0, '${pythonSrcPath}')
from knowledge_base import KnowledgeBaseLoader
import json

kb_path = '${kbPath}'
kb = KnowledgeBaseLoader(kb_path=kb_path)
kb.load_yaml()

stats = kb.get_stats()
techniques = kb.get_all_techniques()
contraindications = kb.get_all_contraindications()
forbidden_pairs = kb.get_all_forbidden_pairs()

# 构建技术ID到名称的映射
tech_id_to_name = {t.id: t.canonical for t in techniques}
tech_id_to_aliases = {t.id: t.aliases for t in techniques}

# 构建禁忌证ID到名称的映射
ci_id_to_name = {c.id: c.name for c in contraindications}

# 构建禁忌规则列表
forbidden_rules = []
for fp in forbidden_pairs:
    tech_name = tech_id_to_name.get(fp.technique_id, fp.technique_id)
    ci_names = [ci_id_to_name.get(ci_id, ci_id) for ci_id in fp.contraindication_ids]
    forbidden_rules.append({
        'technique_id': fp.technique_id,
        'technique_name': tech_name,
        'contraindication_ids': fp.contraindication_ids,
        'contraindication_names': ci_names,
        'reason': fp.reason,
        'severity': fp.severity
    })

# 跨技术互斥规则
cross_rules = kb.get_cross_forbidden_pairs()
cross_forbidden_rules = []
for cr in cross_rules:
    cross_forbidden_rules.append({
        'techniques': cr.techniques,
        'reason': cr.reason,
        'severity': cr.severity,
        'condition': cr.condition
    })

result = {
    'stats': stats,
    'forbidden_rules': forbidden_rules,
    'cross_forbidden_rules': cross_forbidden_rules
}
print(json.dumps(result, ensure_ascii=False, indent=2))
`;
    } else if (operation === 'validate') {
      pythonCode = `
import sys
sys.path.insert(0, '${pythonSrcPath}')
from knowledge_base import KnowledgeBaseLoader
from knowledge_base_validator import ForbiddenPatternValidator
import json

kb_path = '${kbPath}'
validator = ForbiddenPatternValidator(kb_path)
is_valid, errors = validator.validate_file()

result = {
    'is_valid': is_valid,
    'errors': errors,
    'error_count': len(errors)
}
print(json.dumps(result, ensure_ascii=False, indent=2))
`;
    } else if (operation === 'reload') {
      pythonCode = `
import sys
sys.path.insert(0, '${pythonSrcPath}')
from knowledge_base import get_default_loader
import json

kb_path = '${kbPath}'
try:
    kb = get_default_loader(kb_path)
    kb.reload()
    stats = kb.get_stats()
    result = {
        'success': True,
        'message': '知识库热重载成功',
        'stats': stats
    }
except Exception as e:
    result = {
        'success': False,
        'message': f'热重载失败: {str(e)}',
        'error': str(e)
    }
print(json.dumps(result, ensure_ascii=False, indent=2))
`;
    } else {
      resolve({ success: false, error: `未知操作: ${operation}` });
      return;
    }

    if (options.verbose) {
      console.error(chalk.gray(`[DEBUG] 执行 Python 知识库操作: ${operation}...`));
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
      resolve({ success: false, error: `无法启动 Python 引擎: ${error.message}` });
    });

    child.on('close', (code) => {
      if (stderr && options.verbose) {
        console.error(chalk.gray(`[DEBUG] Python stderr: ${stderr}`));
      }

      try {
        const trimmed = stdout.trim();
        if (trimmed) {
          const data = JSON.parse(trimmed);
          resolve({ success: true, data });
        } else {
          resolve({ success: false, error: 'Python 引擎未返回有效输出' });
        }
      } catch {
        resolve({ success: false, error: `解析结果失败: ${stdout.substring(0, 200)}` });
      }
    });
  });
}

/**
 * 获取严重程度颜色
 */
function getSeverityColor(severity: string): chalk.Chalk {
  switch (severity) {
    case 'critical':
      return chalk.bgRed.white;
    case 'high':
      return chalk.bgKeyword('orange').white;
    case 'medium':
      return chalk.bgYellow.black;
    case 'low':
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
 * 打印知识库列表（table 格式）
 */
function printKbListTable(result: KbListResult): void {
  console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════'));
  console.log('📋 康复处方安全卫士 - 知识库概览');
  console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════'));

  // 统计信息
  const stats = result.stats;
  console.log(chalk.bold('\n【统计信息】'));
  console.log(chalk.white(`  技术词典:     ${chalk.cyan(stats.techniques.toString())} 条`));
  console.log(chalk.white(`  禁忌证词典:   ${chalk.cyan(stats.contraindications.toString())} 条`));
  console.log(chalk.white(`  互斥规则:     ${chalk.cyan(stats.forbidden_pairs.toString())} 条`));
  console.log(chalk.white(`  跨技术互斥:   ${chalk.cyan(stats.cross_forbidden_pairs.toString())} 条`));
  console.log(chalk.white(`  参数边界:     ${chalk.cyan(stats.parameter_bounds.toString())} 条`));
  console.log(chalk.white(`  时间窗口:     ${chalk.cyan(stats.timing_windows.toString())} 条`));

  // 互斥规则列表
  if (result.forbidden_rules.length > 0) {
    console.log(chalk.bold('\n【互斥规则列表】'));
    console.log(chalk.gray('─'.repeat(76)));

    for (const rule of result.forbidden_rules) {
      const icon = getSeverityIcon(rule.severity);
      const severityColor = getSeverityColor(rule.severity);

      console.log(`\n  ${icon} ${severityColor(`[${rule.severity.toUpperCase()}]`)} ${chalk.bold(rule.technique_name)}`);
      console.log(chalk.gray(`     禁忌证: ${rule.contraindication_names.join(', ')}`));
      console.log(chalk.gray(`     原因: ${rule.reason}`));
    }
  }

  // 跨技术互斥规则
  if (result.cross_forbidden_rules.length > 0) {
    console.log(chalk.bold('\n【跨技术互斥规则】'));
    console.log(chalk.gray('─'.repeat(76)));

    for (const rule of result.cross_forbidden_rules) {
      const icon = getSeverityIcon(rule.severity);
      const severityColor = getSeverityColor(rule.severity);

      console.log(`\n  ${icon} ${severityColor(`[${rule.severity.toUpperCase()}]`)} ${chalk.bold(rule.techniques.join(' + '))}`);
      console.log(chalk.gray(`     条件: ${rule.condition}`));
      console.log(chalk.gray(`     原因: ${rule.reason}`));
    }
  }

  console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════\n'));
}

/**
 * kb list 命令处理器
 */
export async function kbListCommand(options: KbListOptions): Promise<number> {
  if (!checkKbExists()) {
    console.error(chalk.red('\n[错误] 知识库文件不存在'));
    console.error(chalk.yellow(`[提示] 请检查文件: ${getKbPath()}`));
    return 1;
  }

  console.log(chalk.cyan('\n[信息] 正在加载知识库...'));

  const result = await callPythonKbOperation('list', { verbose: options.verbose });

  if (!result.success) {
    console.error(chalk.red(`\n[错误] 获取知识库列表失败: ${result.error}`));
    return 1;
  }

  const data = result.data as KbListResult;

  if (options.format === 'json') {
    console.log(JSON.stringify(data, null, 2));
  } else {
    printKbListTable(data);
  }

  return 0;
}

/**
 * kb validate 命令处理器
 */
export async function kbValidateCommand(options: KbValidateOptions): Promise<number> {
  if (!checkKbExists()) {
    console.error(chalk.red('\n[错误] 知识库文件不存在'));
    console.error(chalk.yellow(`[提示] 请检查文件: ${getKbPath()}`));
    return 1;
  }

  console.log(chalk.cyan('\n[信息] 正在校验知识库...'));

  const result = await callPythonKbOperation('validate', { verbose: options.verbose });

  if (!result.success) {
    console.error(chalk.red(`\n[错误] 校验失败: ${result.error}`));
    return 1;
  }

  const data = result.data as { is_valid: boolean; errors: string[]; error_count: number };

  console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════'));
  console.log('🔍 知识库校验结果');
  console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════'));

  if (data.is_valid) {
    console.log(chalk.green.bold('\n✅ 知识库校验通过！'));
    console.log(chalk.green('   所有规则定义合法，未发现错误。'));
  } else {
    console.log(chalk.red.bold(`\n❌ 知识库校验失败，发现 ${data.error_count} 个错误:`));
    console.log();

    for (let i = 0; i < data.errors.length; i++) {
      const error = data.errors[i];
      console.log(chalk.red(`   ${i + 1}. ${error}`));
    }
  }

  console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════\n'));

  return data.is_valid ? 0 : 1;
}

/**
 * kb reload 命令处理器
 */
export async function kbReloadCommand(options: KbReloadOptions): Promise<number> {
  if (!checkKbExists()) {
    console.error(chalk.red('\n[错误] 知识库文件不存在'));
    console.error(chalk.yellow(`[提示] 请检查文件: ${getKbPath()}`));
    return 1;
  }

  console.log(chalk.cyan('\n[信息] 正在热重载知识库...'));

  const result = await callPythonKbOperation('reload', { verbose: options.verbose });

  if (!result.success) {
    console.error(chalk.red(`\n[错误] 热重载失败: ${result.error}`));
    return 1;
  }

  const data = result.data as { success: boolean; message: string; stats?: KnowledgeBaseStats; error?: string };

  console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════'));
  console.log('🔄 知识库热重载结果');
  console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════'));

  if (data.success) {
    console.log(chalk.green.bold('\n✅ 热重载成功！'));
    console.log(chalk.cyan(`   ${data.message}`));

    if (data.stats) {
      console.log(chalk.bold('\n【知识库统计】'));
      console.log(chalk.white(`   技术词典:     ${chalk.cyan(data.stats.techniques.toString())} 条`));
      console.log(chalk.white(`   禁忌证词典:   ${chalk.cyan(data.stats.contraindications.toString())} 条`));
      console.log(chalk.white(`   互斥规则:     ${chalk.cyan(data.stats.forbidden_pairs.toString())} 条`));
    }
  } else {
    console.log(chalk.red.bold('\n❌ 热重载失败！'));
    console.log(chalk.red(`   ${data.error || data.message}`));
  }

  console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════\n'));

  return data.success ? 0 : 1;
}

export { KbListOptions, KbValidateOptions, KbReloadOptions, KnowledgeBaseStats, ForbiddenRule, CrossForbiddenRule, KbListResult };
