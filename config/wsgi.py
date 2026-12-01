"""WSGI 入口：生产环境的 web server 通过它启动 Django。现在用 runserver，暂时用不到。"""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()
