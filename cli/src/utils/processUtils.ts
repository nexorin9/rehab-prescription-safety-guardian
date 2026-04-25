/**
 * 康复处方安全卫士 CLI - 进程工具
 * 封装 subprocess 调用，提供统一的 Python 引擎调用接口
 */

import { spawn, SpawnOptions } from 'child_process';
import * as path from 'path';

export interface ProcessResult {
  stdout: string;
  stderr: string;
  exitCode: number;
  success: boolean;
}

export interface PythonEngineOptions {
  module?: string;       // Python 模块名（如 prescription_checker）
  method?: string;       // 模块方法（可选）
  args?: string[];       // 位置参数
  kwargs?: Record<string, string>;  // 关键字参数
  cwd?: string;          // 工作目录
  timeout?: number;      // 超时时间（毫秒）
  pythonPath?: string;   // Python 解释器路径
  verbose?: boolean;     // 是否输出详细日志
}

/**
 * 调用 Python 模块
 * 动态构建 Python 代码并执行，返回解析后的结果
 */
export async function callPythonModule(
  moduleName: string,
  options: PythonEngineOptions = {}
): Promise<ProcessResult> {
  const {
    args = [],
    kwargs = {},
    cwd,
    timeout = 30000,
    verbose = false,
  } = options;

  const projectRoot = path.resolve(__dirname, '../../..');
  const pythonSrcPath = (path.join(projectRoot, 'python', 'src')).replace(/\\/g, '/');

  // 构建 kwargs 字符串
  const kwargsStr = Object.entries(kwargs)
    .map(([k, v]) => `${k}='${v.replace(/'/g, "'\\''")}'`)
    .join(', ');

  // 构建调用代码
  const argsStr = args.map(a => `'${a.replace(/'/g, "'\\''")}'`).join(', ');
  const callStr = kwargsStr
    ? `${moduleName}(${argsStr}${argsStr && kwargsStr ? ', ' : ''}${kwargsStr})`
    : `${moduleName}(${argsStr})`;

  const pythonCode = `
import sys
sys.path.insert(0, '${pythonSrcPath}')
import json
from ${moduleName} import ${moduleName.split('.').pop()}

result = ${callStr}
print(json.dumps(result, ensure_ascii=False, indent=2))
`;

  if (verbose) {
    console.error('[DEBUG] Python 代码:');
    console.error(pythonCode);
  }

  return runPythonCode(pythonCode, { cwd: cwd || projectRoot, timeout, verbose });
}

/**
 * 执行 Python 代码字符串
 */
export async function runPythonCode(
  code: string,
  options: { cwd?: string; timeout?: number; verbose?: boolean } = {}
): Promise<ProcessResult> {
  const { cwd, timeout = 30000, verbose = false } = options;

  const projectRoot = path.resolve(__dirname, '../../..');

  return new Promise((resolve) => {
    const child = spawn('python', ['-c', code], {
      cwd: cwd || projectRoot,
      stdio: ['pipe', 'pipe', 'pipe'],
      env: { ...process.env, PYTHONIOENCODING: 'utf-8' },
    });

    let stdout = '';
    let stderr = '';
    let timedOut = false;

    const timer = setTimeout(() => {
      timedOut = true;
      child.kill();
      if (verbose) {
        console.error('[WARN] Python 进程超时被终止');
      }
    }, timeout);

    child.stdout?.on('data', (data: Buffer) => {
      stdout += data.toString();
    });

    child.stderr?.on('data', (data: Buffer) => {
      stderr += data.toString();
    });

    child.on('error', (error) => {
      clearTimeout(timer);
      if (verbose) {
        console.error('[ERROR] 无法启动 Python:', error.message);
      }
      resolve({
        stdout: '',
        stderr: error.message,
        exitCode: -1,
        success: false,
      });
    });

    child.on('close', (code) => {
      clearTimeout(timer);

      // 过滤 stderr 中的 INFO 日志（如果非 verbose 模式）
      if (!verbose && stderr) {
        const errorLines = stderr.split('\n').filter(
          line => line.startsWith('ERROR:') || line.startsWith('Traceback')
        );
        stderr = errorLines.join('\n');
      }

      resolve({
        stdout: stdout.trim(),
        stderr: stderr.trim(),
        exitCode: code || 0,
        success: code === 0 && !timedOut,
      });
    });
  });
}

/**
 * 检查 Python 引擎是否可用
 */
export function checkPythonEngine(): boolean {
  try {
    const projectRoot = path.resolve(__dirname, '../../..');
    const srcPath = path.join(projectRoot, 'python', 'src');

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
 * 获取 Python 引擎路径
 */
export function getPythonEnginePath(): string {
  const projectRoot = path.resolve(__dirname, '../../..');
  return path.join(projectRoot, 'python', 'main.py');
}

/**
 * 获取 Python 源码目录
 */
export function getPythonSrcPath(): string {
  const projectRoot = path.resolve(__dirname, '../../..');
  return path.join(projectRoot, 'python', 'src');
}

/**
 * 获取知识库路径
 */
export function getKnowledgeBasePath(): string {
  const projectRoot = path.resolve(__dirname, '../../..');
  return path.join(projectRoot, 'data', 'knowledge_base.yaml');
}

// 导入 fs 用于 checkPythonEngine
import * as fs from 'fs';

export default {
  callPythonModule,
  runPythonCode,
  checkPythonEngine,
  getPythonEnginePath,
  getPythonSrcPath,
  getKnowledgeBasePath,
};
