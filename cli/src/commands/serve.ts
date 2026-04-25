/**
 * 康复处方安全卫士 CLI - serve 命令实现
 *
 * Web API 服务器：
 * - 启动 Express.js Web 服务器
 * - 提供 REST API：POST /check、POST /check/batch、GET /knowledge-base
 * - 集成 Python 引擎调用层
 */

import express, { Request, Response, NextFunction } from 'express';
import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';
import chalk from 'chalk';

interface ServeOptions {
  port: string;
  host: string;
  reloadKb: boolean;
  verbose?: boolean;
}

interface CheckRequest {
  text?: string;
  file?: string;
}

interface BatchCheckRequest {
  files?: string[];
  dir?: string;
}

interface KbStatus {
  status: 'loaded' | 'error';
  path: string;
  rules_count?: number;
  last_modified?: string;
  error?: string;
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
 * 调用 Python 引擎检查处方
 */
async function callPythonEngine(
  prescriptionText: string,
  verbose: boolean = false
): Promise<object> {
  return new Promise((resolve, reject) => {
    const projectRoot = path.resolve(__dirname, '../../..');
    const pythonSrcPath = (path.join(projectRoot, 'python', 'src')).replace(/\\/g, '/');
    const kbPath = (path.join(projectRoot, 'data', 'knowledge_base.yaml')).replace(/\\/g, '/');

    const escapedText = prescriptionText.replace(/'/g, "'\\''");
    const pythonCode = `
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

    if (verbose) {
      console.error(chalk.gray('[DEBUG] 调用 Python 模块进行处方检查...'));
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
        if (verbose) {
          console.error(chalk.red(`[ERROR] Python stderr: ${stderr}`));
        }
      }

      try {
        const trimmed = stdout.trim();
        if (trimmed) {
          const report = JSON.parse(trimmed);
          resolve(report);
        } else {
          reject(new Error('Python 引擎未返回有效输出'));
        }
      } catch (error) {
        reject(new Error('解析检查结果失败'));
      }
    });
  });
}

/**
 * 调用 Python 引擎批量检查
 */
async function callPythonEngineBatch(
  filePaths: string[],
  verbose: boolean = false
): Promise<object> {
  return new Promise((resolve, reject) => {
    const projectRoot = path.resolve(__dirname, '../../..');
    const pythonSrcPath = (path.join(projectRoot, 'python', 'src')).replace(/\\/g, '/');
    const kbPath = (path.join(projectRoot, 'data', 'knowledge_base.yaml')).replace(/\\/g, '/');

    const escapedPaths = filePaths.map(p => p.replace(/'/g, "'\\''")).join("','");
    const pythonCode = `
import sys
sys.path.insert(0, '${pythonSrcPath}')
from prescription_checker import PrescriptionChecker
import json

kb_path = '${kbPath}'
checker = PrescriptionChecker(kb_path=kb_path)

file_paths = ['${escapedPaths}']
all_results = []
for fp in file_paths:
    results = checker.check_from_file(fp)
    all_results.extend(results)

report = {
    'report_type': 'rehab_prescription_batch_check',
    'generated_at': all_results[0].check_time if all_results else '',
    'total_prescriptions': len(all_results),
    'total_files': len(file_paths),
    'summary': {
        'total': len(all_results),
        'extreme_risk_count': sum(1 for r in all_results if r.risk_result.risk_level == '极高'),
        'high_risk_count': sum(1 for r in all_results if r.risk_result.risk_level == '高'),
        'medium_risk_count': sum(1 for r in all_results if r.risk_result.risk_level == '中'),
        'low_risk_count': sum(1 for r in all_results if r.risk_result.risk_level == '低'),
        'total_violations': sum(len(r.violations) for r in all_results)
    },
    'results': [r.to_dict() for r in all_results]
}
print(json.dumps(report, ensure_ascii=False, indent=2))
`;

    if (verbose) {
      console.error(chalk.gray('[DEBUG] 调用 Python 模块进行批量检查...'));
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
        if (verbose) {
          console.error(chalk.red(`[ERROR] Python stderr: ${stderr}`));
        }
      }

      try {
        const trimmed = stdout.trim();
        if (trimmed) {
          const report = JSON.parse(trimmed);
          resolve(report);
        } else {
          reject(new Error('Python 引擎未返回有效输出'));
        }
      } catch (error) {
        reject(new Error('解析批量检查结果失败'));
      }
    });
  });
}

/**
 * 获取知识库状态
 */
async function getKnowledgeBaseStatus(verbose: boolean = false): Promise<KbStatus> {
  const kbPath = getKbPath();

  if (!fs.existsSync(kbPath)) {
    return {
      status: 'error',
      path: kbPath,
      error: '知识库文件不存在'
    };
  }

  try {
    const stats = fs.statSync(kbPath);
    const pythonSrcPath = (path.join(path.resolve(__dirname, '../../..'), 'python', 'src')).replace(/\\/g, '/');
    const escapedKbPath = kbPath.replace(/'/g, "'\\''");

    return new Promise((resolve) => {
      const pythonCode = `
import sys
sys.path.insert(0, '${pythonSrcPath}')
from knowledge_base import KnowledgeBaseLoader
import json

kb_path = '${escapedKbPath}'
loader = KnowledgeBaseLoader(kb_path)
loader.load()
rules = loader.get_forbidden_pairs()
print(json.dumps({
    'rules_count': len(rules),
    'status': 'loaded'
}, ensure_ascii=False))
`;

      if (verbose) {
        console.error(chalk.gray('[DEBUG] 获取知识库状态...'));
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
          status: 'error',
          path: kbPath,
          last_modified: stats.mtime.toISOString(),
          error: `无法加载知识库: ${error.message}`
        });
      });

      child.on('close', (code) => {
        if (code === 0 && stdout.trim()) {
          try {
            const result = JSON.parse(stdout.trim());
            resolve({
              status: 'loaded',
              path: kbPath,
              rules_count: result.rules_count,
              last_modified: stats.mtime.toISOString()
            });
          } catch {
            resolve({
              status: 'loaded',
              path: kbPath,
              last_modified: stats.mtime.toISOString()
            });
          }
        } else {
          resolve({
            status: 'error',
            path: kbPath,
            last_modified: stats.mtime.toISOString(),
            error: stderr || '无法加载知识库'
          });
        }
      });
    });
  } catch (error) {
    return {
      status: 'error',
      path: kbPath,
      error: error instanceof Error ? error.message : String(error)
    };
  }
}

/**
 * 创建 Express 应用
 */
function createApp(verbose: boolean = false) {
  const app = express();

  // 中间件
  app.use(express.json());

  // 请求日志中间件
  app.use((req: Request, _res: Response, next: NextFunction) => {
    if (verbose) {
      console.error(chalk.gray(`[${new Date().toISOString()}] ${req.method} ${req.path}`));
    }
    next();
  });

  // 健康检查端点
  app.get('/health', (_req: Request, res: Response) => {
    res.json({
      status: 'ok',
      service: 'rehab-prescription-safety-guardian',
      version: '1.0.0',
      timestamp: new Date().toISOString()
    });
  });

  // 获取知识库状态
  app.get('/knowledge-base', async (req: Request, res: Response) => {
    try {
      const status = await getKnowledgeBaseStatus(verbose);
      res.json(status);
    } catch (error) {
      res.status(500).json({
        status: 'error',
        error: error instanceof Error ? error.message : String(error)
      });
    }
  });

  // 单处方检查
  app.post('/check', async (req: Request, res: Response) => {
    try {
      const { text, file } = req.body as CheckRequest;

      if (!text && !file) {
        res.status(400).json({
          error: '必须提供 text 或 file 参数'
        });
        return;
      }

      if (file && !fs.existsSync(file)) {
        res.status(400).json({
          error: `文件不存在: ${file}`
        });
        return;
      }

      const prescriptionText = text || `file:${file}`;
      const result = await callPythonEngine(prescriptionText, verbose);
      res.json(result);
    } catch (error) {
      res.status(500).json({
        error: error instanceof Error ? error.message : String(error)
      });
    }
  });

  // 批量检查
  app.post('/check/batch', async (req: Request, res: Response) => {
    try {
      const { files, dir } = req.body as BatchCheckRequest;

      if (!files && !dir) {
        res.status(400).json({
          error: '必须提供 files 数组或 dir 目录路径'
        });
        return;
      }

      let filePaths: string[] = [];

      if (files && Array.isArray(files)) {
        filePaths = files;
        // 验证所有文件存在
        for (const fp of filePaths) {
          if (!fs.existsSync(fp)) {
            res.status(400).json({
              error: `文件不存在: ${fp}`
            });
            return;
          }
        }
      } else if (dir) {
        if (!fs.existsSync(dir)) {
          res.status(400).json({
            error: `目录不存在: ${dir}`
          });
          return;
        }

        // 读取目录下所有 JSON/CSV 文件
        const entries = fs.readdirSync(dir, { withFileTypes: true });
        for (const entry of entries) {
          if (entry.isFile()) {
            const ext = path.extname(entry.name).toLowerCase();
            if (ext === '.json' || ext === '.csv') {
              filePaths.push(path.join(dir, entry.name));
            }
          }
        }
      }

      if (filePaths.length === 0) {
        res.status(400).json({
          error: '未找到任何 JSON 或 CSV 文件'
        });
        return;
      }

      const result = await callPythonEngineBatch(filePaths, verbose);
      res.json(result);
    } catch (error) {
      res.status(500).json({
        error: error instanceof Error ? error.message : String(error)
      });
    }
  });

  // 错误处理中间件
  app.use((err: Error, _req: Request, res: Response, _next: NextFunction) => {
    console.error(chalk.red(`[ERROR] ${err.message}`));
    if (verbose) {
      console.error(chalk.gray(err.stack || ''));
    }
    res.status(500).json({
      error: err.message
    });
  });

  return app;
}

/**
 * serve 命令处理器
 */
export async function serveCommand(options: ServeOptions): Promise<number> {
  // 检查 Python 引擎
  if (!checkPythonEngine()) {
    console.error(chalk.red('\n[错误] Python 引擎未找到'));
    console.error(chalk.yellow('[提示] 请确保 python/src/prescription_checker.py 存在'));
    return 1;
  }

  const port = parseInt(options.port, 10);
  if (isNaN(port) || port < 1 || port > 65535) {
    console.error(chalk.red('\n[错误] 无效的端口号'));
    return 1;
  }

  const host = options.host || '0.0.0.0';
  const verbose = options.verbose || false;

  // 创建 Express 应用
  const app = createApp(verbose);

  // 启动服务器
  const server = app.listen(port, host, () => {
    console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════'));
    console.log(chalk.bold.cyan('  🛡️  康复处方安全卫士 Web API 服务器'));
    console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════'));
    console.log(chalk.white(`  地址: http://${host}:${port}`));
    console.log(chalk.white(`  知识库热重载: ${options.reloadKb ? '启用' : '禁用'}`));
    console.log(chalk.white(`  详细日志: ${verbose ? '启用' : '禁用'}`));
    console.log(chalk.bold.cyan('═══════════════════════════════════════════════════════════'));
    console.log(chalk.cyan('\n📡 可用 API 端点:'));
    console.log(chalk.cyan('  GET  /health          - 健康检查'));
    console.log(chalk.cyan('  GET  /knowledge-base  - 获取知识库状态'));
    console.log(chalk.cyan('  POST /check           - 单处方检查 (body: { text: string })'));
    console.log(chalk.cyan('  POST /check/batch     - 批量检查 (body: { files: string[] } 或 { dir: string })'));
    console.log(chalk.bold.cyan('\n═══════════════════════════════════════════════════════════\n'));
    console.log(chalk.gray('  按 Ctrl+C 停止服务器\n'));
  });

  // 处理服务器错误
  server.on('error', (error: NodeJS.ErrnoException) => {
    if (error.code === 'EADDRINUSE') {
      console.error(chalk.red(`\n[错误] 端口 ${port} 已被占用`));
    } else {
      console.error(chalk.red(`\n[错误] 服务器错误: ${error.message}`));
    }
    process.exit(1);
  });

  // 处理进程终止信号
  const shutdown = () => {
    console.log(chalk.cyan('\n\n[信息] 正在关闭服务器...'));
    server.close(() => {
      console.log(chalk.green('[信息] 服务器已关闭'));
      process.exit(0);
    });
  };

  process.on('SIGINT', shutdown);
  process.on('SIGTERM', shutdown);

  return 0;
}

export { ServeOptions };
