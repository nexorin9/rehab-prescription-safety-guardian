/**
 * 康复处方安全卫士 CLI - 文件工具
 * 提供文件读写和路径处理函数
 */

import * as fs from 'fs';
import * as path from 'path';

export interface FileInfo {
  path: string;
  name: string;
  extension: string;
  size: number;
  isFile: boolean;
  isDirectory: boolean;
}

/**
 * 读取文件内容
 */
export function readFile(filePath: string, encoding: BufferEncoding = 'utf-8'): string {
  return fs.readFileSync(filePath, { encoding });
}

/**
 * 写入文件内容
 */
export function writeFile(filePath: string, content: string, encoding: BufferEncoding = 'utf-8'): void {
  const dir = path.dirname(filePath);
  if (!fs.existsSync(dir)) {
    fs.mkdirSync(dir, { recursive: true });
  }
  fs.writeFileSync(filePath, content, { encoding });
}

/**
 * 读取 JSON 文件
 */
export function readJsonFile<T = unknown>(filePath: string): T {
  const content = readFile(filePath);
  return JSON.parse(content) as T;
}

/**
 * 写入 JSON 文件（格式化）
 */
export function writeJsonFile<T = unknown>(filePath: string, data: T, indent: number = 2): void {
  const content = JSON.stringify(data, null, indent);
  writeFile(filePath, content);
}

/**
 * 检查文件是否存在
 */
export function fileExists(filePath: string): boolean {
  return fs.existsSync(filePath) && fs.statSync(filePath).isFile();
}

/**
 * 检查目录是否存在
 */
export function directoryExists(dirPath: string): boolean {
  return fs.existsSync(dirPath) && fs.statSync(dirPath).isDirectory();
}

/**
 * 获取文件信息
 */
export function getFileInfo(filePath: string): FileInfo | null {
  if (!fs.existsSync(filePath)) {
    return null;
  }

  const stat = fs.statSync(filePath);
  return {
    path: filePath,
    name: path.basename(filePath),
    extension: path.extname(filePath),
    size: stat.size,
    isFile: stat.isFile(),
    isDirectory: stat.isDirectory(),
  };
}

/**
 * 列出目录中的所有文件
 */
export function listFiles(dirPath: string, extensions?: string[]): string[] {
  if (!fs.existsSync(dirPath) || !fs.statSync(dirPath).isDirectory()) {
    return [];
  }

  const files = fs.readdirSync(dirPath);
  const result: string[] = [];

  for (const file of files) {
    const filePath = path.join(dirPath, file);
    const stat = fs.statSync(filePath);

    if (stat.isFile()) {
      if (extensions) {
        const ext = path.extname(file).toLowerCase();
        if (extensions.map(e => e.toLowerCase()).includes(ext)) {
          result.push(filePath);
        }
      } else {
        result.push(filePath);
      }
    }
  }

  return result;
}

/**
 * 递归列出目录中所有文件
 */
export function listFilesRecursive(dirPath: string, extensions?: string[]): string[] {
  const result: string[] = [];

  function walk(dir: string): void {
    if (!fs.existsSync(dir) || !fs.statSync(dir).isDirectory()) {
      return;
    }

    const files = fs.readdirSync(dir);
    for (const file of files) {
      const filePath = path.join(dir, file);
      const stat = fs.statSync(filePath);

      if (stat.isFile()) {
        if (extensions) {
          const ext = path.extname(file).toLowerCase();
          if (extensions.map(e => e.toLowerCase()).includes(ext)) {
            result.push(filePath);
          }
        } else {
          result.push(filePath);
        }
      } else if (stat.isDirectory()) {
        walk(filePath);
      }
    }
  }

  walk(dirPath);
  return result;
}

/**
 * 创建目录（如果不存在）
 */
export function ensureDirectory(dirPath: string): void {
  if (!fs.existsSync(dirPath)) {
    fs.mkdirSync(dirPath, { recursive: true });
  }
}

/**
 * 删除文件（如果存在）
 */
export function deleteFile(filePath: string): boolean {
  if (fs.existsSync(filePath) && fs.statSync(filePath).isFile()) {
    fs.unlinkSync(filePath);
    return true;
  }
  return false;
}

/**
 * 复制文件
 */
export function copyFile(sourcePath: string, destPath: string): void {
  const destDir = path.dirname(destPath);
  ensureDirectory(destDir);
  fs.copyFileSync(sourcePath, destPath);
}

/**
 * 获取项目根目录
 */
export function getProjectRoot(): string {
  // 从 cli/src/utils/ 上级上级上级 = 项目根目录
  // utils -> src -> cli -> project-root
  return path.resolve(__dirname, '../../..');
}

/**
 * 获取数据目录路径
 */
export function getDataDir(): string {
  return path.join(getProjectRoot(), 'data');
}

/**
 * 获取模板目录路径
 */
export function getTemplatesDir(): string {
  return path.join(getProjectRoot(), 'templates');
}

/**
 * 读取处方样例文件
 */
export function readSamplePrescriptions(): unknown[] {
  const samplePath = path.join(getDataDir(), 'sample_prescriptions.json');
  if (fileExists(samplePath)) {
    const data = readJsonFile<{ prescriptions?: unknown[] }>(samplePath);
    return data.prescriptions || [];
  }
  return [];
}

/**
 * 读取知识库文件
 */
export function readKnowledgeBase(): string {
  const kbPath = path.join(getDataDir(), 'knowledge_base.yaml');
  if (fileExists(kbPath)) {
    return readFile(kbPath);
  }
  throw new Error(`知识库文件不存在: ${kbPath}`);
}

export default {
  readFile,
  writeFile,
  readJsonFile,
  writeJsonFile,
  fileExists,
  directoryExists,
  getFileInfo,
  listFiles,
  listFilesRecursive,
  ensureDirectory,
  deleteFile,
  copyFile,
  getProjectRoot,
  getDataDir,
  getTemplatesDir,
  readSamplePrescriptions,
  readKnowledgeBase,
};
