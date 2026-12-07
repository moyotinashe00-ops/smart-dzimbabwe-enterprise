#!/bin/sh
# Start command for a hosted copy (Railway runs `sh start.sh`).
# 1. bring the database up to date, 2. create the staff account / demo data if needed,
# 3. run the periodic jobs (payouts, refunds, expiring unpaid bookings) every 10 minutes in the background,
# 4. serve the site.
set -e
python manage.py migrate --noinput
python manage.py prepare_site

if [ "${RUN_PLATFORM_TASKS:-1}" = "1" ]; then
  (
    n=0
    while true; do
      sleep 600
      n=$((n + 1))
      if [ $((n % 144)) -eq 0 ]; then
        python manage.py run_platform_tasks --daily || true
      else
        python manage.py run_platform_tasks || true
      fi
    done
  ) &
fi

exec gunicorn smart_dzimbabwe.wsgi --bind "0.0.0.0:${PORT:-8080}" --workers "${WEB_WORKERS:-2}" --threads 4 \
  --timeout 120 --access-logfile -
