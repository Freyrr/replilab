#!/bin/bash
# Crea il sito con i dati dimostrativi inclusi in ERPNext, poi avvia server e proxy.
set -e
cd /home/frappe/frappe-bench
bench set-config -g db_host erpnext-db
bench set-config -g redis_cache redis://erpnext-redis:6379/0
bench set-config -g redis_queue redis://erpnext-redis:6379/1
bench set-config -g redis_socketio redis://erpnext-redis:6379/2
bench new-site prova --db-root-password "$DB_PASSWORD" --admin-password "$ADMIN_PASSWORD" \
  --mariadb-user-host-login-scope='%' --install-app erpnext
cd sites
../env/bin/python /seeds/prepara_erpnext.py setup
nginx-entrypoint.sh &
exec start.sh
