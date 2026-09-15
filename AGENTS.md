# Motor Inspection — Guía de trabajo para el agente

## Flujo de trabajo (dinámica del equipo)

1. **Probar en el servidor local** (`http://localhost:8005` o el IP del server de desarrollo):
   - La app corre con Docker en el server (container `motor-inspection`, puerto `8005`).
   - Backend: `http://<IP>:8005/api/v1/health` → `{"status":"ok"}`.
   - Frontend: `http://<IP>:8005/` (servido por FastAPI desde `frontend/dist`).

2. **Cada modificación** (código frontend o backend):
   - Frontend: `cd frontend && npm run build` (genera `dist/`).
   - Reiniciar el servicio en el server:
     ```bash
     bash scripts/start_server.sh
     ```
     (buildea la imagen Docker, mata el container viejo `docker rm -f motor-inspection` para liberar el puerto `8005`, y levanta de nuevo con la BD `motor-inspection-db` persistida).
   - **Importante**: antes de levantar, verificar que el puerto no esté ocupado (`ss -tln | grep 8005`). El script ya mata el container viejo, pero si algo más ocupa el puerto, avisar.

3. **Commit + push a Git** cuando el usuario lo pida (nunca sin pedido explícito):
   - Repo: `https://git.example.com/usuario/ocrchasis.git` (rama `master`).
   - En el server el SSL de Git está desactivado (`git config http.sslVerify false` local del repo).

4. **Deploy en producción** lo hace el usuario en **Portainer de la empresa** (no desde acá). El stack usa `docker-compose.prod.yml`.

## Notas técnicas clave

- **Modelo YOLO** (`model.pt`): está en `.gitignore` (no va al repo). En el server vive en `./model.pt` y el Dockerfile lo copia si existe; si no, lo baja con `gdown` (fallback).
- **Torch CPU-only**: el Dockerfile instala torch/torchvision con `--index-url .../cpu` para no bajar los wheels NVIDIA (el server no tiene GPU y el disco es chico).
- **BD local de desarrollo**: postgres container `motor-inspection-db`, base `motor_inspection` (user/pass `postgres/postgres`). Las tablas y migraciones se crean solas al arrancar.
- **API**: el frontend usa `window.location.origin` como base (mismo origen), y WS en `/api/v1/preview/stream` para el preview de cámara.
- **OJO con el puerto**: en el server los puertos `8001`, `8012`, `5173`, `5432`, `3000`, `8011` están ocupados por otros servicios. La app usa `8005` (libre).

## Entorno

- El server de desarrollo es accesible por `ssh usuario@localhost` y el proyecto vive en `.`.
- No hay sudo sin password. Comandos que requieran root se piden al usuario.