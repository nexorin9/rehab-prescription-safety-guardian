#!/usr/bin/env node
/**
 * 康复处方安全卫士 CLI 可执行脚本
 * 通过 npm link 建立全局链接后，可直接使用 rehab-check 命令
 */

const { spawn } = require('child_process');
const path = require('path');

// 获取项目根目录（cli -> 项目根目录）
const projectRoot = path.resolve(__dirname, '..');

// CLI 主入口 TypeScript 文件
const cliEntry = path.join(projectRoot, 'src', 'index.ts');

// 传递所有命令行参数给 ts-node
// 使用 npx 来正确处理 Windows 上的 .cmd 文件
const args = ['npx', 'ts-node', cliEntry, ...process.argv.slice(2)];

// 使用 spawn 运行
const child = spawn('npx', ['ts-node', cliEntry, ...process.argv.slice(2)], {
  cwd: projectRoot,
  stdio: 'inherit',
  shell: true,
});

// 转发退出码
child.on('close', (code) => {
  process.exit(code || 0);
});

child.on('error', (err) => {
  console.error('启动失败:', err.message);
  process.exit(1);
});
