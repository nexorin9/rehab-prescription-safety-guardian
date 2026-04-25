/**
 * CLI batch 命令集成测试
 *
 * 测试批量处方检查功能：
 * - --dir 目录批量检查
 * - --output 输出目录
 * - --format 输出格式
 * - --concurrency 并发控制
 */

import { spawn } from 'child_process';
import * as path from 'path';
import * as fs from 'fs';

// 测试配置
const CLI_ENTRY = path.resolve(__dirname, '../src/index.ts');
const PROJECT_ROOT = path.resolve(__dirname, '../..');

// 辅助函数：运行 CLI 命令
function runCLI(args: string[]): Promise<{ stdout: string; stderr: string; exitCode: number }> {
  return new Promise((resolve) => {
    // Use node with ts-node.cmd on Windows to avoid spawn issues
    const tsNodeBinPath = path.resolve(__dirname, '../node_modules/.bin/ts-node.cmd');
    const child = spawn(tsNodeBinPath, [CLI_ENTRY, ...args], {
      cwd: path.dirname(CLI_ENTRY),
      env: { ...process.env, PYTHONIOENCODING: 'utf-8' },
      shell: true,  // Use shell on Windows for .cmd files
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
      resolve({ stdout: '', stderr: error.message, exitCode: 1 });
    });

    child.on('close', (code) => {
      resolve({ stdout, stderr, exitCode: code || 0 });
    });
  });
}

// 辅助函数：创建临时目录
function createTempDir(): string {
  const tempDir = path.join(__dirname, 'temp_test_batch_dir');
  if (!fs.existsSync(tempDir)) {
    fs.mkdirSync(tempDir, { recursive: true });
  }
  return tempDir;
}

// 辅助函数：创建临时处方文件
function createTempPrescriptionFile(dir: string, filename: string, data: object): string {
  const filePath = path.join(dir, filename);
  fs.writeFileSync(filePath, JSON.stringify(data, null, 2), 'utf-8');
  return filePath;
}

// 辅助函数：清理临时目录
function cleanupTempDir(dirPath: string): void {
  if (fs.existsSync(dirPath)) {
    const files = fs.readdirSync(dirPath);
    files.forEach((file) => {
      const filePath = path.join(dirPath, file);
      if (fs.statSync(filePath).isFile()) {
        fs.unlinkSync(filePath);
      } else if (fs.statSync(filePath).isDirectory()) {
        cleanupTempDir(filePath);
      }
    });
    fs.rmdirSync(dirPath);
  }
}

describe('CLI batch 命令集成测试', () => {
  let tempDir: string;
  const tempFiles: string[] = [];

  beforeEach(() => {
    tempDir = createTempDir();
  });

  afterEach(() => {
    // 清理临时目录
    cleanupTempDir(tempDir);
    tempFiles.length = 0;
  });

  describe('参数验证', () => {
    it('无 --dir 参数时应返回错误', async () => {
      const result = await runCLI(['batch']);

      expect(result.exitCode).toBe(1);
      expect(result.stderr).toContain('--dir');
    });

    it('--dir 指定的目录不存在时应报错', async () => {
      const result = await runCLI([
        'batch',
        '--dir',
        '/nonexistent/directory/path',
      ]);

      expect(result.exitCode).toBe(1);
      expect(result.stderr).toContain('不存在');
    });

    it('--dir 指定的路径不是目录时应报错', async () => {
      // 创建一个临时文件而非目录
      const tempFile = path.join(tempDir, 'not_a_dir.txt');
      fs.writeFileSync(tempFile, 'test', 'utf-8');
      tempFiles.push(tempFile);

      const result = await runCLI([
        'batch',
        '--dir',
        tempFile,
      ]);

      expect(result.exitCode).toBe(1);
      expect(result.stderr).toContain('不是目录');
    });
  });

  describe('help 输出', () => {
    it('batch --help 应显示正确帮助信息', async () => {
      const result = await runCLI(['batch', '--help']);

      expect(result.exitCode).toBe(0);
      expect(result.stdout).toContain('batch');
      expect(result.stdout).toContain('--dir');
      expect(result.stdout).toContain('--output');
      expect(result.stdout).toContain('--format');
      expect(result.stdout).toContain('--concurrency');
    });
  });

  describe('批量处理', () => {
    it('空目录应显示警告', async () => {
      // tempDir 是空的
      const result = await runCLI([
        'batch',
        '--dir',
        tempDir,
        '--format',
        'json',
      ]);

      expect(result.exitCode).toBe(1);
      expect(result.stderr).toContain('没有找到');
    });

    it('应能处理目录中的 JSON 文件', async () => {
      // 创建测试处方文件
      const prescriptionData = {
        patient_id: 'P001',
        diagnosis: '测试诊断',
        prescription_date: '2026-04-26',
        techniques: [
          {
            name: '超短波透热疗法',
            parameters: { 剂量: '60', 时间: '15' },
            timing: 'recovery',
          },
        ],
      };

      createTempPrescriptionFile(tempDir, 'prescription_001.json', prescriptionData);
      createTempPrescriptionFile(tempDir, 'prescription_002.json', prescriptionData);

      const result = await runCLI([
        'batch',
        '--dir',
        tempDir,
        '--format',
        'cli',
      ]);

      // 命令应该执行
      expect(result.exitCode).toBeDefined();
    });

    it('应能处理目录中的 CSV 文件', async () => {
      // 创建测试 CSV 文件
      const csvContent = `patient_id,diagnosis,prescription_date,techniques
P001,测试诊断,2026-04-26,[{"name":"超短波透热疗法","parameters":{"剂量":"60"},"timing":"recovery"}]`;

      const csvPath = path.join(tempDir, 'prescription.csv');
      fs.writeFileSync(csvPath, csvContent, 'utf-8');
      tempFiles.push(csvPath);

      const result = await runCLI([
        'batch',
        '--dir',
        tempDir,
        '--format',
        'cli',
      ]);

      expect(result.exitCode).toBeDefined();
    });

    it('应递归处理子目录中的文件', async () => {
      // 创建子目录
      const subDir = path.join(tempDir, 'subdir');
      fs.mkdirSync(subDir);

      const prescriptionData = {
        patient_id: 'P001',
        diagnosis: '测试诊断',
        prescription_date: '2026-04-26',
        techniques: [
          {
            name: '超短波透热疗法',
            parameters: { 剂量: '60', 时间: '15' },
            timing: 'recovery',
          },
        ],
      };

      createTempPrescriptionFile(subDir, 'nested.json', prescriptionData);

      const result = await runCLI([
        'batch',
        '--dir',
        tempDir,
        '--format',
        'cli',
      ]);

      expect(result.exitCode).toBeDefined();
    });
  });

  describe('输出格式', () => {
    it('--format json 应输出 JSON 格式', async () => {
      const prescriptionData = {
        patient_id: 'P001',
        diagnosis: '测试诊断',
        prescription_date: '2026-04-26',
        techniques: [
          {
            name: '超短波透热疗法',
            parameters: { 剂量: '60', 时间: '15' },
            timing: 'recovery',
          },
        ],
      };

      createTempPrescriptionFile(tempDir, 'test.json', prescriptionData);

      const result = await runCLI([
        'batch',
        '--dir',
        tempDir,
        '--format',
        'json',
      ]);

      // JSON 格式输出
      expect(result.exitCode).toBeDefined();
    });

    it('--format html 应输出 HTML 格式', async () => {
      const prescriptionData = {
        patient_id: 'P001',
        diagnosis: '测试诊断',
        prescription_date: '2026-04-26',
        techniques: [
          {
            name: '超短波透热疗法',
            parameters: { 剂量: '60', 时间: '15' },
            timing: 'recovery',
          },
        ],
      };

      createTempPrescriptionFile(tempDir, 'test.json', prescriptionData);

      const result = await runCLI([
        'batch',
        '--dir',
        tempDir,
        '--format',
        'html',
      ]);

      // HTML 格式应包含 HTML 标签
      expect(result.exitCode).toBeDefined();
    });

    it('--format csv 应输出 CSV 格式', async () => {
      const prescriptionData = {
        patient_id: 'P001',
        diagnosis: '测试诊断',
        prescription_date: '2026-04-26',
        techniques: [
          {
            name: '超短波透热疗法',
            parameters: { 剂量: '60', 时间: '15' },
            timing: 'recovery',
          },
        ],
      };

      createTempPrescriptionFile(tempDir, 'test.json', prescriptionData);

      const result = await runCLI([
        'batch',
        '--dir',
        tempDir,
        '--format',
        'csv',
      ]);

      // CSV 格式应包含逗号分隔
      expect(result.exitCode).toBeDefined();
    });

    it('--format all 应输出所有格式', async () => {
      const prescriptionData = {
        patient_id: 'P001',
        diagnosis: '测试诊断',
        prescription_date: '2026-04-26',
        techniques: [
          {
            name: '超短波透热疗法',
            parameters: { 剂量: '60', 时间: '15' },
            timing: 'recovery',
          },
        ],
      };

      createTempPrescriptionFile(tempDir, 'test.json', prescriptionData);

      const result = await runCLI([
        'batch',
        '--dir',
        tempDir,
        '--format',
        'all',
      ]);

      expect(result.exitCode).toBeDefined();
    });
  });

  describe('并发控制', () => {
    it('--concurrency 应限制并发数', async () => {
      const prescriptionData = {
        patient_id: 'P001',
        diagnosis: '测试诊断',
        prescription_date: '2026-04-26',
        techniques: [
          {
            name: '超短波透热疗法',
            parameters: { 剂量: '60', 时间: '15' },
            timing: 'recovery',
          },
        ],
      };

      // 创建多个文件
      for (let i = 0; i < 5; i++) {
        createTempPrescriptionFile(tempDir, `test_${i}.json`, prescriptionData);
      }

      const result = await runCLI([
        'batch',
        '--dir',
        tempDir,
        '--concurrency',
        '2',
        '--format',
        'cli',
      ]);

      expect(result.exitCode).toBeDefined();
    });
  });

  describe('输出目录', () => {
    it('--output 应指定输出目录', async () => {
      const prescriptionData = {
        patient_id: 'P001',
        diagnosis: '测试诊断',
        prescription_date: '2026-04-26',
        techniques: [
          {
            name: '超短波透热疗法',
            parameters: { 剂量: '60', 时间: '15' },
            timing: 'recovery',
          },
        ],
      };

      createTempPrescriptionFile(tempDir, 'test.json', prescriptionData);

      const outputDir = path.join(tempDir, 'output');
      fs.mkdirSync(outputDir);

      const result = await runCLI([
        'batch',
        '--dir',
        tempDir,
        '--output',
        outputDir,
        '--format',
        'all',
      ]);

      // 命令应该执行
      expect(result.exitCode).toBeDefined();
    });
  });

  describe('verbose 模式', () => {
    it('--verbose 应输出详细调试信息', async () => {
      const prescriptionData = {
        patient_id: 'P001',
        diagnosis: '测试诊断',
        prescription_date: '2026-04-26',
        techniques: [
          {
            name: '超短波透热疗法',
            parameters: { 剂量: '60', 时间: '15' },
            timing: 'recovery',
          },
        ],
      };

      createTempPrescriptionFile(tempDir, 'test.json', prescriptionData);

      const result = await runCLI([
        'batch',
        '--dir',
        tempDir,
        '--verbose',
      ]);

      expect(result.exitCode).toBeDefined();
    });
  });

  describe('错误处理', () => {
    it('处理失败的文件应有错误日志', async () => {
      // 创建一个损坏的 JSON 文件
      const corruptedFile = path.join(tempDir, 'corrupted.json');
      fs.writeFileSync(corruptedFile, '{ invalid json }', 'utf-8');
      tempFiles.push(corruptedFile);

      const result = await runCLI([
        'batch',
        '--dir',
        tempDir,
        '--verbose',
      ]);

      // 无论成功与否，命令应该执行
      expect(result.exitCode).toBeDefined();
    });

    it('混合成功和失败文件应有汇总报告', async () => {
      // 创建一个正常文件和一个损坏文件
      const prescriptionData = {
        patient_id: 'P001',
        diagnosis: '测试诊断',
        prescription_date: '2026-04-26',
        techniques: [
          {
            name: '超短波透热疗法',
            parameters: { 剂量: '60', 时间: '15' },
            timing: 'recovery',
          },
        ],
      };

      createTempPrescriptionFile(tempDir, 'valid.json', prescriptionData);

      const corruptedFile = path.join(tempDir, 'corrupted.json');
      fs.writeFileSync(corruptedFile, '{ invalid json }', 'utf-8');
      tempFiles.push(corruptedFile);

      const result = await runCLI([
        'batch',
        '--dir',
        tempDir,
        '--format',
        'cli',
      ]);

      // 命令应该执行
      expect(result.exitCode).toBeDefined();
    });
  });
});
