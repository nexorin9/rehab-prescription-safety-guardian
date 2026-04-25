#!/usr/bin/env node

import { program } from 'commander';
import * as path from 'path';

/**
 * 康复处方安全卫士 CLI 主入口
 * 对接 Python 引擎，提供 check/serve/report 等命令
 */

// 全局版本号
const CLI_VERSION = '1.0.0';

/**
 * 配置全局参数
 */
function configureGlobalOptions(): void {
  program
    .name('rehab-check')
    .description('康复处方安全卫士 CLI - 检测康复理疗处方安全性风险')
    .version(CLI_VERSION)
    .option('-v, --verbose', '输出详细执行信息', false)
    .option('-o, --output <path>', '指定输出文件路径')
    .hook('preAction', (thisCommand) => {
      const opts = thisCommand.opts();
      if (opts.verbose) {
        console.error('[DEBUG] 命令参数:', thisCommand.args);
        console.error('[DEBUG] 选项:', opts);
      }
    });
}

/**
 * 注册子命令
 * 注意：实际命令实现在对应的 commands/*.ts 文件中
 */
function registerCommands(): void {
  // check 命令 - 单处方检查
  const checkCmd = program
    .command('check')
    .description('检查单条康复处方安全性')
    .option('-t, --text <text>', '处方文本（直接传入）')
    .option('-f, --file <path>', '从文件读取处方')
    .option('--format <format>', '输出格式: json|cli', 'cli')
    .option('--host <host>', 'API 服务器地址', 'http://localhost:3000')
    .option('--port <port>', 'API 服务器端口', '3000');

  // 动态导入 check 命令实现（避免循环依赖）
  checkCmd.action(async (options) => {
    const { checkCommand } = await import('./commands/check');
    const verbose = program.opts().verbose;
    const output = program.opts().output;

    const exitCode = await checkCommand({
      text: options.text,
      file: options.file,
      format: options.format || 'cli',
      host: options.host || 'http://localhost:3000',
      port: options.port || '3000',
      verbose,
      output,
    });

    process.exit(exitCode);
  });

  // batch 命令 - 批量检查
  const batchCmd = program
    .command('batch')
    .description('批量检查多个处方文件')
    .option('-d, --dir <path>', '处方文件目录（必填）')
    .option('-o, --output <path>', '输出目录（默认当前目录）')
    .option('--format <format>', '输出格式: cli|json|html|csv|all', 'cli')
    .option('--host <host>', 'API 服务器地址', 'http://localhost:3000')
    .option('--port <port>', 'API 服务器端口', '3000')
    .option('-c, --concurrency <num>', '并发处理数', '5');

  batchCmd.action(async (options) => {
    const { batchCommand } = await import('./commands/batch');
    const verbose = program.opts().verbose;
    const output = program.opts().output;

    const exitCode = await batchCommand({
      dir: options.dir,
      output: output,
      format: options.format || 'cli',
      host: options.host || 'http://localhost:3000',
      port: options.port || '3000',
      concurrency: parseInt(options.concurrency || '5', 10),
      verbose,
    });

    process.exit(exitCode);
  });

  // serve 命令 - Web API 服务器
  program
    .command('serve')
    .description('启动 Web API 服务器')
    .option('-p, --port <port>', '服务器端口', '3000')
    .option('-h, --host <host>', '服务器地址', '0.0.0.0')
    .option('--reload-kb', '启用知识库热重载', false)
    .action(async (options) => {
      const { serveCommand } = await import('./commands/serve');
      const verbose = program.opts().verbose;

      const exitCode = await serveCommand({
        port: options.port || '3000',
        host: options.host || '0.0.0.0',
        reloadKb: options.reloadKb || false,
        verbose,
      });

      process.exit(exitCode);
    });

  // kb 命令 - 知识库管理
  const kbCmd = program
    .command('kb')
    .description('知识库管理命令');

  kbCmd
    .command('list')
    .description('列出所有禁忌规则')
    .option('--format <format>', '输出格式: table|json', 'table')
    .action(async (options) => {
      const { kbListCommand } = await import('./commands/kb');
      const verbose = program.opts().verbose;

      const exitCode = await kbListCommand({
        format: options.format || 'table',
        verbose,
      });

      process.exit(exitCode);
    });

  kbCmd
    .command('validate')
    .description('校验知识库合法性')
    .action(async () => {
      const { kbValidateCommand } = await import('./commands/kb');
      const verbose = program.opts().verbose;

      const exitCode = await kbValidateCommand({ verbose });

      process.exit(exitCode);
    });

  kbCmd
    .command('reload')
    .description('热重载知识库')
    .action(async () => {
      const { kbReloadCommand } = await import('./commands/kb');
      const verbose = program.opts().verbose;

      const exitCode = await kbReloadCommand({ verbose });

      process.exit(exitCode);
    });

  // report 命令 - 生成综合报告
  program
    .command('report')
    .description('从批量检查结果生成汇总报告')
    .option('-i, --input <path>', '批量检查结果目录（必填）')
    .option('-o, --output <path>', '报告输出路径')
    .option('-t, --type <type>', '报告类型: summary|detail', 'summary')
    .option('--format <format>', '导出格式: html|csv', 'html')
    .action(async (options) => {
      const { reportCommand } = await import('./commands/report');
      const verbose = program.opts().verbose;

      const exitCode = await reportCommand({
        input: options.input || './results',
        output: options.output,
        type: options.type || 'summary',
        format: options.format || 'html',
        verbose,
      });

      process.exit(exitCode);
    });
}

/**
 * 全局错误处理
 */
function setupErrorHandling(): void {
  process.on('uncaughtException', (error: Error) => {
    console.error('\n[错误] 捕获到未处理的异常:');
    console.error(`[错误] ${error.message}`);
    if (program.opts().verbose) {
      console.error('[详细] ', error.stack);
    }
    console.error('\n请尝试使用 --verbose 选项获取更多信息');
    console.error('或提交 Issue 到: https://github.com/your-repo/rehab-prescription-safety-guardian/issues');
    process.exit(1);
  });

  process.on('unhandledRejection', (reason: unknown, promise: Promise<unknown>) => {
    console.error('\n[错误] 捕获到未处理的 Promise 拒绝:');
    console.error(`[错误] Reason: ${reason}`);
    if (program.opts().verbose) {
      console.error('[详细] Promise:', promise);
    }
    process.exit(1);
  });

  // SIGINT (Ctrl+C) 处理
  process.on('SIGINT', () => {
    console.log('\n\n[信息] 收到中断信号，正在退出...');
    process.exit(0);
  });
}

/**
 * 打印欢迎信息
 */
function printBanner(): void {
  const banner = `
╔═══════════════════════════════════════════════════════════════╗
║                                                               ║
║      ♻️  康复处方安全卫士 CLI v${CLI_VERSION.padEnd(27)} ♻️     ║
║                                                               ║
║     保障康复理疗处方安全 · 规避可预防的安全事件              ║
║                                                               ║
╚═══════════════════════════════════════════════════════════════╝
`;
  console.log(banner);
}

/**
 * 验证 Python 引擎可用性
 */
async function checkPythonEngine(): Promise<boolean> {
  const { execSync } = require('child_process');
  const projectRoot = path.resolve(__dirname, '../..');

  try {
    // 检查 Python 是否可用
    execSync('python --version', { cwd: projectRoot, stdio: 'pipe' });
    return true;
  } catch (error) {
    console.error('[警告] Python 引擎不可用，部分功能可能受影响');
    console.error('[提示] 请确保已安装 Python 3.8+');
    return false;
  }
}

/**
 * CLI 主入口
 */
async function main(): Promise<void> {
  // 打印欢迎信息
  printBanner();

  // 设置全局错误处理
  setupErrorHandling();

  // 配置全局参数
  configureGlobalOptions();

  // 注册子命令
  registerCommands();

  // 检查 Python 引擎
  await checkPythonEngine();

  // 解析命令行参数
  program.parse(process.argv);

  // 如果没有任何命令，打印帮助信息
  if (process.argv.length === 2) {
    program.help();
  }
}

// 导出供测试使用
export { main, configureGlobalOptions, registerCommands, printBanner };

// 直接运行时执行 main
if (require.main === module) {
  main().catch((error) => {
    console.error('[致命错误]', error);
    process.exit(1);
  });
}
