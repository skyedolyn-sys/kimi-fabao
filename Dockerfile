# 构建 Python 3.11 镜像，支持 PDF/DOCX 解析 + LLM 调用
FROM python:3.11-slim

# 环境变量
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PIP_NO_CACHE_DIR=1

# 安装系统依赖（PDF 解析 + Office 文档）
RUN apt-get update && apt-get install -y --no-install-recommends \
    libmupdf-dev \
    mupdf-tools \
    poppler-utils \
    tesseract-ocr \
    tesseract-ocr-chi-sim \
    libreoffice \
    ghostscript \
    && rm -rf /var/lib/apt/lists/*

# 工作目录
WORKDIR /app

# 复制依赖文件
COPY pyproject.toml ./

# 先安装依赖（利用 Docker 缓存）
RUN pip install --no-cache-dir -e .

# 复制应用代码
COPY . .

# 非 root 用户（可选，增加安全性）
RUN useradd -m appuser && chown -R appuser:appuser /app
USER appuser

# 默认启动命令
ENTRYPOINT ["python", "-m", "kimi_fabao"]
CMD ["--help"]