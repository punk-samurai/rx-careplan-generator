"""
Django settings - MVP version, deliberately kept to the bare minimum.

Some intentional shortcomings:
- DEBUG=True: errors show a detailed debug page. Handy in development,
  but must be turned off before going live (Day 8)
"""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent

# Development-only secret key. In production it belongs in .env, same idea as the API key
SECRET_KEY = os.environ.get("DJANGO_SECRET_KEY", "dev-only-insecure-key")

DEBUG = True
ALLOWED_HOSTS = ["*"]

# Only our own app. Django's built-in apps (admin, auth, ...) need a database, so skip them for now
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
        "APP_DIRS": True,  # automatically look for HTML in orders/templates/
        "OPTIONS": {},
    },
]

WSGI_APPLICATION = "config.wsgi.application"

# PostgreSQL, running as the "db" service in docker-compose.yml.
# Connection details come from environment variables, never hardcoded.
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": os.environ.get("POSTGRES_HOST", "localhost"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "NAME": os.environ.get("POSTGRES_DB", "careplan"),
        "USER": os.environ.get("POSTGRES_USER", "careplan"),
        "PASSWORD": os.environ.get("POSTGRES_PASSWORD", ""),
    }
}

# Primary keys are auto-incrementing 64-bit integers (surrogate keys)
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

USE_TZ = True

# ---------------------------------------------------------------------------
# Logging: where log lines go and what they look like.
# Code only calls logger.info(...); this config decides the destination.
#   - console: shows up in the terminal / `docker compose logs`
#   - file:    appended to logs/app.log, so it survives after the terminal is closed
# logs/*.log is ignored by git (see .gitignore).
# ---------------------------------------------------------------------------
LOG_DIR = BASE_DIR / "logs"
LOG_DIR.mkdir(exist_ok=True)

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "standard": {
            # e.g. 2026-12-01 15:30:02 INFO orders.views 2. Calling LLM (claude-opus-5-5)...
            "format": "%(asctime)s %(levelname)s %(name)s %(message)s",
            "datefmt": "%Y-%m-%d %H:%M:%S",
        },
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "standard",
        },
        "file": {
            "class": "logging.FileHandler",
            "filename": LOG_DIR / "app.log",
            "formatter": "standard",
        },
    },
    "loggers": {
        # Our app's logs: INFO and above go to both the terminal and the file
        "orders": {
            "handlers": ["console", "file"],
            "level": "INFO",
        },
    },
}
