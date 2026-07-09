#!/bin/sh
set -e

# Tunggu Postgres siap dulu sebelum start app.
# Ini fallback tambahan di luar `depends_on: condition: service_healthy`
# di docker-compose.yml — supaya tetap aman kalau dijalankan lewat
# `docker run` langsung tanpa compose, atau di orchestrator lain.
DB_HOST="${DB_HOST:-host.docker.internal}"
DB_PORT="${DB_PORT:-5432}"

echo "[entrypoint] Menunggu PostgreSQL di ${DB_HOST}:${DB_PORT}..."

RETRIES=30
until python -c "
import socket, sys
try:
    s = socket.create_connection(('${DB_HOST}', ${DB_PORT}), timeout=2)
    s.close()
except Exception:
    sys.exit(1)
" 2>/dev/null; do
    RETRIES=$((RETRIES - 1))
    if [ "$RETRIES" -le 0 ]; then
        echo "[entrypoint] ERROR: PostgreSQL tidak siap-siap setelah 30x percobaan, menyerah."
        exit 1
    fi
    sleep 1
done

echo "[entrypoint] PostgreSQL siap. Menjalankan app..."
exec "$@"
