# Motor Inspection - Guía de trabajo

## Flujo de trabajo

1. **Ejecutar en entorno local / desarrollo**
   - Backend: `uvicorn app.main:app --host 0.0.0.0 --port 8000` desde `backend/`, o vía Docker (`docker compose up -d --build`).
   - Healthcheck: `GET http://localhost:8000/api/v1/health` -> `{"status":"ok"}`.
   - Frontend: `cd frontend && npm install && npm run dev`; en producción FastAPI sirve `frontend/dist`.
   - Configurar las variables de entorno a partir de `backend/.env.example` y `frontend/.env.example` (base de datos, OpenRouter, Zebra). No commitear `.env`.

2. **Cada modificación (frontend o backend)**
   - Frontend: `cd frontend && npm run build` (genera `dist/`).
   - Con Docker, reconstruir y reiniciar: `docker compose up -d --build` o `bash scripts/start_server.sh` (script de referencia para un servidor con Docker; ajustar nombres/puertos al entorno).
   - Verificar antes que el puerto esté libre.

3. **Commits y despliegue**
   - Hacer commit/push solo cuando se solicite explícitamente, siguiendo el flujo y las ramas del repositorio.
   - El despliegue a producción se realiza desde la plataforma de contenedores del entorno (por ejemplo, Portainer), usando la configuración de cada ambiente.

## Notas técnicas clave

- **Modelo YOLO** (`model.pt`): está en `.gitignore` (no se versiona). El Dockerfile lo copia si está presente en el contexto de build o lo descarga como fallback.
- **Torch CPU-only**: el Dockerfile instala torch/torchvision desde el índice CPU para no bajar wheels NVIDIA.
- **Base local de desarrollo**: PostgreSQL 16 en Docker, base `motor_inspection`; las credenciales se definen por `.env` (`DATABASE_URL`). Las tablas y migraciones se crean automáticamente al arrancar.
- **API**: el frontend usa `window.location.origin` como base (mismo origen) y WebSocket en `/api/v1/preview/stream` para el preview de cámara.
- **Puertos**: backend `PORT` (8000 por defecto; `scripts/start_server.sh` usa 8005). Verificar disponibilidad antes de levantar.

## Entorno

- Cada entorno define su propio `.env` (no versionado) y su propia infraestructura.
- Las credenciales, hosts internos y tokens no deben agregarse al repositorio.
