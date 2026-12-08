#!/bin/sh
set -eu
python manage.py migrate --noinput
if [ "${OYNA_DEV_SEED:-0}" = "1" ]; then
  python manage.py seed_demo
  python manage.py seed_schedules
fi
exec gunicorn config.wsgi --bind 0.0.0.0:8000 --workers 2
