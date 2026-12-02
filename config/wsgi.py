"""WSGI entry point: production web servers start Django through this. Not used yet (we use runserver)."""
import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
application = get_wsgi_application()
