#!/bin/bash
# Arranque de Motor Inspection en el server (sin docker-compose).
# Usa docker run directo. Puerto por defecto: 8005
set -e
cd "$(dirname "$0")/.."

PORT="${PORT:-8005}"
NAME_APP="motor-inspection"
NAME_DB="motor-inspection-db"

echo "==> [1/4] Postgres ($NAME_DB)..."
if ! docker ps -a --format '{{.Names}}' | grep -qx "$NAME_DB"; then
  docker run -d --name "$NAME_DB" \
    --restart unless-stopped \
    -e POSTGRES_DB=motor_inspection \
    -e POSTGRES_USER=postgres \
    -e POSTGRES_PASSWORD=postgres \
    -v motor_pgdata:/var/lib/postgresql/data \
    postgres:16-alpine >/dev/null
  echo "    creado"
else
  if ! docker ps --format '{{.Names}}' | grep -qx "$NAME_DB"; then
    docker start "$NAME_DB" >/dev/null
    echo "    arrancado"
  else
    echo "    ya corriendo"
  fi
fi

echo "==> [2/4] Esperando postgres..."
for i in $(seq 1 30); do
  if docker exec "$NAME_DB" pg_isready -U postgres >/dev/null 2>&1; then
    echo "    postgres listo"
    break
  fi
  sleep 1
done

echo "==> [3/4] Build imagen app..."
docker build -t "$NAME_APP:latest" .

echo "==> [4/4] Container app en puerto $PORT..."
docker rm -f "$NAME_APP" >/dev/null 2>&1 || true
docker run -d --name "$NAME_APP" \
  --restart unless-stopped \
  --link "$NAME_DB" \
  -e DATABASE_URL="postgresql://postgres:postgres@$NAME_DB:5432/motor_inspection" \
  -e MODEL_PATH=/app/model.pt \
  -e PORT="$PORT" \
  -p "$PORT:$PORT" \
  -v motor_uploads:/app/data/uploads \
  -v motor_outputs:/app/data/outputs \
  "$NAME_APP:latest" >/dev/null

echo ""
echo "==> OK: http://$(hostname -I | awk '{print $1}'):$PORT"
echo "    Logs: docker logs -f $NAME_APP"