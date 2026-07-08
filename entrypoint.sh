#!/usr/bin/env bash
# Prepare the app, then either run a one-off command or serve with Gunicorn.
set -e

# Make sure the database directory exists (used when DJANGO_DB_PATH points
# at a mounted volume, e.g. /app/data/db.sqlite3).
if [ -n "${DJANGO_DB_PATH}" ]; then
  mkdir -p "$(dirname "${DJANGO_DB_PATH}")"
fi

echo "Applying database migrations..."
python manage.py migrate --noinput

# docker compose run passes a command after the service name, e.g.
#   docker compose run --rm web python manage.py createsuperuser
# In that case, run it and skip Gunicorn.
if [ "$#" -gt 0 ]; then
  exec "$@"
fi

echo "Collecting static files..."
python manage.py collectstatic --noinput

echo "Starting Gunicorn on 0.0.0.0:8000..."
exec gunicorn kana_project.wsgi:application \
    --bind 0.0.0.0:8000 \
    --workers 3
