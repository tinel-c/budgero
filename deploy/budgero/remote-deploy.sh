#!/usr/bin/env bash
set -euo pipefail

APP_DIR="${APP_DIR:-/opt/budgero}"
OLD_DIR="${OLD_BNAB_DIR:-/opt/bnab}"

mkdir -p "$APP_DIR"
cd "$APP_DIR"

if [ ! -f .env ]; then
  cp .env.example .env
fi

# Free host ports 80/443 from the previous BNAB stack (leave data volumes intact).
if [ -f "$OLD_DIR/docker-compose.yml" ]; then
  echo "Stopping legacy BNAB compose in $OLD_DIR ..."
  (cd "$OLD_DIR" && docker compose down) || true
fi

echo "Pulling and starting Budgero ..."
docker compose pull
docker compose up -d

echo "Waiting for Budgero to boot ..."
sleep 5

# Capture first-boot admin credentials if present.
LOGS="$(docker compose logs budgero 2>&1 || true)"
if echo "$LOGS" | grep -q "Admin account created"; then
  umask 077
  {
    echo "# Generated $(date -u +%Y-%m-%dT%H:%M:%SZ)"
    echo "$LOGS" | sed -n '/Admin account created/,/Save this password/p'
    echo
    echo "App:   https://bnab.top/"
    echo "Admin: https://bnab.top/admin"
  } > /root/budgero-admin-credentials.txt
  chmod 600 /root/budgero-admin-credentials.txt
  echo "Saved admin credentials to /root/budgero-admin-credentials.txt"
else
  echo "No new admin credentials in logs (volume may already be initialized)."
fi

docker compose ps
docker compose exec -T budgero /app/budgero --help >/dev/null 2>&1 || true
sleep 3
curl -fsS -o /dev/null -w "http_root %{http_code}\n" http://127.0.0.1/ || true
curl -fsS -o /dev/null -w "https_root %{http_code}\n" https://bnab.top/ || true
curl -fsS -o /dev/null -w "https_health %{http_code}\n" https://bnab.top/api/v1/health || true

echo "Deploy complete."
