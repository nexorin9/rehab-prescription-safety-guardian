# 康复处方安全卫士 - Docker 构建文件
# 支持 Python 引擎和 Node.js CLI

# ==================== Python 构建阶段 ====================
FROM python:3.11-slim AS python-builder

WORKDIR /build/python

# 安装 Python 依赖
COPY python/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 复制 Python 源代码
COPY python/src/ ./src/
COPY python/main.py .
COPY data/ ./data/
COPY templates/ ./templates/

# ==================== Node.js 构建阶段 ====================
FROM node:18 AS node-builder

WORKDIR /build/cli

# 复制 package.json 并安装依赖
COPY cli/package.json cli/package-lock.json* ./
RUN npm ci --only=production && npm cache clean --force

# 复制 TypeScript 源代码并编译
COPY cli/tsconfig.json .
COPY cli/src/ ./src/
RUN npm run build

# 复制编译后的 CLI 文件
COPY --from=python-builder /build/python /app/python
COPY cli/dist/ ./dist/
COPY cli/bin/ ./bin/
COPY data/ ./data/
COPY templates/ ./templates/

# ==================== 最终镜像 ====================
FROM python:3.11-slim

WORKDIR /app

# 安装 Node.js 运行时
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl \
    && curl -fsSL https://deb.nodesource.com/setup_18.x | bash - \
    && apt-get install -y nodejs \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# 复制 Python 引擎
COPY --from=python-builder /build/python /app/python

# 复制 Node.js CLI（已编译）
COPY --from=node-builder /build/cli /app/cli

# 设置环境变量
ENV PYTHONPATH=/app/python
ENV PATH="/app/python:${PATH}"

# 创建非 root 用户
RUN useradd -m -s /bin/bash rehab && \
    chown -R rehab:rehab /app

USER rehab

# 默认命令
CMD ["python", "/app/python/main.py", "--help"]

# ==================== 暴露端口（用于 Web API） ====================
EXPOSE 3000

# 标签
LABEL maintainer="rehab-safety-guardian"
LABEL description="康复处方安全卫士 - 检测康复理疗处方安全性风险"
LABEL version="1.0.0"
