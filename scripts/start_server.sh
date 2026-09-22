#!/bin/bash
# Arranque de Motor Inspection en el server (sin docker-compose).
# Usa docker run directo. Puerto por defecto: 8005
set -e
cd "$(dirname "$0")/.."

# Opcional: cargar variables (OPENROUTER_API_KEY, OPENROUTER_MODEL, umbrales...)
# desde ./.env si existe
if [ -f ".env" ]; then
  echo "==> Cargando variables desde .env"
  set -a; . ./.env; set +a
fi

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
# VITE_BASE_PATH="/": este server dev expone el frontend en la raíz (:8005/).
# En prod (Portainer/nginx) se buildea con /ocrchasis/ (default del Dockerfile).
docker build --build-arg VITE_BASE_PATH=/ -t "$NAME_APP:latest" .

echo "==> [4/4] Container app en puerto $PORT..."
docker rm -f "$NAME_APP" >/dev/null 2>&1 || true
docker run -d --name "$NAME_APP" \
  --restart unless-stopped \
  --link "$NAME_DB" \
  -e DATABASE_URL="postgresql://postgres:postgres@$NAME_DB:5432/motor_inspection" \
  -e MODEL_PATH=/app/model.pt \
  -e PORT="$PORT" \
  -e OPENROUTER_API_KEY="${OPENROUTER_API_KEY:-}" \
  -e OPENROUTER_MODEL="${OPENROUTER_MODEL:-qwen/qwen3-vl-30b-a3b-instruct}" \
  -e OPENROUTER_BASE_URL="${OPENROUTER_BASE_URL:-https://openrouter.ai/api/v1}" \
  -e MOTOR_CONFIRM_FRAMES="${MOTOR_CONFIRM_FRAMES:-2}" \
  -e ETIQUETA_CONFIRM_FRAMES="${ETIQUETA_CONFIRM_FRAMES:-4}" \
  -e DETECTION_CONFIDENCE="${DETECTION_CONFIDENCE:-0.20}" \
  -e OCR_MIN_CONFIDENCE="${OCR_MIN_CONFIDENCE:-0.05}" \
  -e ETIQUETA_CONFIDENCE="${ETIQUETA_CONFIDENCE:-0.15}" \
  -e COOLDOWN_SEC="${COOLDOWN_SEC:-2.0}" \
  -p "$PORT:$PORT" \
  -v motor_uploads:/app/data/uploads \
  -v motor_outputs:/app/data/outputs \
  "$NAME_APP:latest" >/dev/null

echo ""
echo "==> OK: http://$(hostname -I | awk '{print $1}'):$PORT"
echo "    Logs: docker logs -f $NAME_APP"