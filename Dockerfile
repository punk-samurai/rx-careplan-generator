# 基础镜像：一个装好了 Python 3.12 的精简 Linux
FROM python:3.12-slim

# 让 print / log 立刻输出到 terminal，不要缓存
ENV PYTHONUNBUFFERED=1

# 容器里的工作目录
WORKDIR /app

# 先只拷 requirements.txt 再装依赖：依赖没变时 Docker 会复用缓存，重新 build 更快
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# 再拷贝全部代码
COPY . .

# 启动 Django 开发服务器；0.0.0.0 表示接受容器外部（你的浏览器）的请求
CMD ["python", "manage.py", "runserver", "0.0.0.0:8000"]
