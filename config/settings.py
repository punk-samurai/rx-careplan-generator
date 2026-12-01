"""
Django 设置 —— MVP 版本，故意精简到最少。

注意几个"故意的缺陷"：
- 没有 DATABASES：数据存在内存里（Day 3 加 PostgreSQL）
- DEBUG=True：出错时会显示详细报错页面，方便开发，但上线前必须关掉（Day 8）
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# 开发用的 secret key。真正上线要放进 .env，和 API key 一个道理
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key")

DEBUG = True
ALLOWED_HOSTS = ["*"]

# 只装我们自己的 app。Django 自带的 admin/auth 等都需要数据库，先不要
INSTALLED_APPS = [
    "orders",
]

MIDDLEWARE = [
    "django.middleware.common.CommonMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,  # 自动去 orders/templates/ 找 HTML
        "OPTIONS": {},
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# 没有数据库！—— Day 3 会在这里加上 PostgreSQL
DATABASES = {}

USE_TZ = True
