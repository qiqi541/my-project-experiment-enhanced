FROM python:3.9-slim
WORKDIR /app

# 安装处理加密算法所需的系统依赖
RUN apt-get update && apt-get install -y \
    gcc \
    libssl-dev \
    libffi-dev \
    && rm -rf /var/lib/apt/lists/*

# 安装 Flask 以及新增的加密库 cryptography
RUN pip install flask cryptography

COPY . .
CMD ["python", "app.py"]
