/**
 * 康复处方安全卫士 CLI - 工具函数库统一导出
 */

// 颜色工具
export {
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
} from './colors';

export { default as colors } from './colors';

// 格式化工具
export {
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
} from './formatter';

export { default as formatter } from './formatter';

// 文件工具
export {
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
  FileInfo,
} from './fileUtils';

export { default as fileUtils } from './fileUtils';

// 进程工具
export {
  callPythonModule,
  runPythonCode,
  checkPythonEngine,
  getPythonEnginePath,
  getPythonSrcPath,
  getKnowledgeBasePath,
  ProcessResult,
  PythonEngineOptions,
} from './processUtils';

export { default as processUtils } from './processUtils';
