"""WSGI entry point (used by Gunicorn in Docker)."""

import os

from django.core.wsgi import get_wsgi_application

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "kana_project.settings")

application = get_wsgi_application()
