# Motor Inspection · Visión Artificial + LLM para inspección de motores

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](./LICENSE)

Sistema full-stack que verifica en tiempo real que el **número de motor grabado en el metal** coincida con el **número de la etiqueta / código de barras** en una línea de montaje. Detecta la región de interés con YOLOv8, lee el serial grabado con OCR multimodal vía LLM, valida el código de barras y, si hay diferencia, genera o imprime la etiqueta correcta en una impresora Zebra.

Proyecto de portfolio: el repositorio incluye código, documentación de arquitectura y pruebas unitarias, sin credenciales ni datos de producción.

---

## Impacto de negocio

- **Automatiza una validación crítica de calidad:** compara el número grabado en el motor con la etiqueta/código de barras sin depender de la lectura visual del operador.
- **Reduce reprocesos y etiquetas incorrectas:** ante un mismatch, genera e imprime la etiqueta correcta usando el número de motor como fuente de verdad.
- **Trazabilidad auditable:** conserva sesiones, resultados, tiempos por etapa e historial, con reportes PDF para seguimiento y auditoría.
- **Operación en planta:** interfaz web y APK Android, preview de cámara, comparación split-screen y flujos por foto, video o RTSP.

---

## Qué resuelve

- **Inspección automática de motores**: detección de la zona con caracteres estampados (`nmotor`) y de etiquetas (`netiqueta`) mediante un modelo YOLO custom.
- **OCR multimodal**: clasificación MOTOR / ETIQUETA / FONDO + transcripción del serial con OpenRouter (`qwen/qwen3-vl-30b-a3b-instruct`), descartando etiquetas de papel o fondos.
- **Validación de códigos de barras**: lectura con `pyzbar` + OpenCV (rotaciones, preprocesamiento y región de interés) y validación contra la etiqueta.
- **Matching motor ↔ etiqueta**: comparación exacta con preservación de mayúsculas, espacios y símbolos; validación difusa y score de similitud en `/api/v1/validate`.
- **Flujos flexibles**:
  - Inspección puntual por foto (`/inspect`, `/inspect-label`).
  - Procesamiento asíncrono de video con cola de trabajos y polling de progreso.
  - Streaming en vivo por RTSP/cámara con preview por WebSocket.
  - Flujo bidireccional: se puede empezar por la etiqueta o por el motor.
- **Impresión Zebra (ZPL por TCP raw, puerto 9100)**: generación de etiqueta correcta a partir del número de motor, impresión directa, realineación de rollo y calibración de medidas/gap.
- **Trazabilidad**: sesiones de validación, historial de resultados, métricas de tiempos por etapa y exportación/reporte PDF con ReportLab.
- **HMI responsive**: interfaz React para escritorio y móvil, con preview de cámara, comparación split-screen ETIQUETA | MOTOR y confirmación de impresión.

---

## Arquitectura

```mermaid
flowchart LR
    U["Operador / Cámara / Android"] -->|"foto, video o RTSP"| API["FastAPI /api/v1"]
    API --> YOLO["YOLOv8 (model.pt)"]
    YOLO --> OCR["OCR multimodal LLM (OpenRouter)"]
    YOLO --> BC["Código de barras (pyzbar/OpenCV)"]
    OCR --> MATCH["Match motor ↔ etiqueta"]
    BC --> MATCH
    MATCH --> DB[("PostgreSQL")]
    MATCH --> ZPL["Zebra ZPL :9100"]
    MATCH --> PDF["Etiqueta PDF (ReportLab)"]
    API --> HMI["React + Vite + Tailwind (web / APK Capacitor)"]
```

Para el detalle de flujos, reglas de validación, umbrales y estructura interna, ver [`diagrama.md`](./diagrama.md).

---

## Stack

| Capa | Tecnología |
|---|---|
| **Backend** | Python 3.11, FastAPI, Uvicorn, SQLAlchemy, Pydantic, Alembic, psycopg2, httpx |
| **Visión / OCR** | Ultralytics YOLOv8, OpenCV headless, Pillow, pyzbar, OpenRouter (Qwen VL multimodal) |
| **Impresión / reportes** | ZPL por TCP raw (Zebra), ReportLab, python-barcode (Code128) |
| **Base de datos** | PostgreSQL 16 (Docker) |
| **Frontend** | React 18, Vite 6, Tailwind CSS, Axios, Capacitor 8 (Android) |
| **Infra** | Docker multi-stage (Node 20 + Python 3.11), Docker Compose |
| **Tests** | `unittest` (lógica de matching y normalización de etiquetas) |

---

## Estructura del repositorio

```text
ocrchasis/
├── backend/
│   ├── app/
│   │   ├── main.py              # FastAPI, middlewares, migraciones y healthcheck
│   │   ├── config.py            # Configuración por variables de entorno
│   │   ├── database.py          # Engine/sesión SQLAlchemy
│   │   ├── models.py            # Record y Session de inspección/validación
│   │   ├── schemas.py           # DTOs Pydantic
│   │   ├── process_worker.py    # Worker de procesamiento de video
│   │   ├── routers/             # inspect, process, results, sessions, streams, preview, rtsp, metrics, label
│   │   └── services/            # yolo_detector, openrouter_ocr, barcode, match, video, zebra, label_text
│   ├── tests/                   # Tests unitarios de matching y etiquetas
│   ├── scripts/                 # Scripts auxiliares de análisis/backfill
│   ├── .env.example             # Plantilla de variables de entorno
│   └── requirements.txt
├── frontend/
│   ├── src/                     # Componentes React y hooks (useProcess, useValidation, useSessions)
│   ├── android/                 # Proyecto Android generado por Capacitor
│   ├── .env.example
│   ├── package.json
│   └── vite.config.js
├── scripts/                     # start_server.sh, build-apk.sh, pruebas Zebra
├── Dockerfile
├── docker-compose.yml
├── Makefile
├── diagrama.md                  # Diagrama de arquitectura y reglas de negocio
└── AGENTS.md                    # Guía de trabajo del proyecto
```

---

## Inicio rápido

### 1. Docker Compose (recomendado)

```bash
# Copiar la plantilla a la raíz del proyecto y completar valores
cp backend/.env.example .env

# Levantar PostgreSQL + backend (compila también el frontend)
docker compose up -d --build

# Verificar salud
curl http://localhost:8000/api/v1/health
```

Abrir `http://localhost:8000`. En Windows PowerShell usar `Copy-Item backend\.env.example .env`.

> El contenedor descarga `model.pt` como fallback si no está en el contexto de build. Para usar un modelo propio, colocar `model.pt` en la raíz antes de construir la imagen.

### 2. Desarrollo local

Backend:

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
source .venv/bin/activate

# Torch CPU-only (opcional, recomendado en máquinas sin GPU)
pip install torch torchvision --index-url https://download.pytorch.org/whl/cpu
pip install -r requirements.txt

uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Configurar las variables en un `.env` en la raíz del proyecto (misma plantilla que `backend/.env.example`) y colocar el modelo en `model.pt` o definir `MODEL_PATH`.

Frontend:

```bash
cd frontend
npm install
# Apuntar al backend local
# frontend/.env -> VITE_API_URL=http://localhost:8000
npm run dev
```

> El proxy de Vite (`vite.config.js`) apunta por defecto a `127.0.0.1:8010`; si el backend corre en otro puerto, definir `VITE_API_URL` en `frontend/.env` o ajustar el proxy.

### 3. APK Android

```bash
bash scripts/build-apk.sh 1.0.0 http://<IP-del-backend>:8000
```

El script compila el frontend con `VITE_API_URL`, sincroniza Capacitor y genera el APK release sin firmar en la raíz del repo.

### 4. Tests

```bash
cd backend
python -m unittest discover -s tests -v
```

---

## API principal

Todos los endpoints tienen prefijo `/api/v1`.

| Método | Endpoint | Descripción |
|---|---|---|
| `GET` | `/health` | Estado del servicio |
| `GET` | `/metrics` | Métricas de tiempo/etapas |
| `POST` | `/inspect` | Inspección de una imagen del motor (YOLO + OCR) |
| `POST` | `/inspect-label` | Inspección de etiqueta (barcode + OCR) |
| `POST` | `/process-video` | Procesamiento asíncrono de video |
| `GET` | `/process/{process_id}/poll` | Polling del progreso del video |
| `POST` | `/stream/start` · `/stream/{id}/stop` | Streaming en vivo |
| `GET` | `/stream/{stream_id}/latest` · `/streams` | Último resultado y listado de streams |
| `POST` | `/session/save` | Guarda una sesión de validación motor ↔ etiqueta |
| `GET` | `/sessions/report` | Historias/reporte de sesiones |
| `GET` | `/results/history` · `/results/{record_id}` | Historial y detalle de resultados |
| `POST` | `/results/clear` | Limpia resultados |
| `POST` | `/validate` | Valida un texto contra la lista de motores/etiquetas |
| `POST` | `/label/generate` · `/label/print` · `/label/align` | PDF de etiqueta, impresión Zebra y realineación |
| `POST`/`GET` | `/rtsp/start` · `/rtsp/stop` · `/rtsp/status` · `/rtsp/mjpeg` | Control de fuente RTSP |
| `WS` | `/preview/stream` | Preview de cámara en tiempo real |

---

## Variables de entorno

La plantilla completa está en [`backend/.env.example`](./backend/.env.example) y [`frontend/.env.example`](./frontend/.env.example). Principales:

| Variable | Default | Uso |
|---|---|---|
| `DATABASE_URL` | `postgresql://postgres:postgres@localhost:5432/motor_inspection` | Conexión PostgreSQL |
| `OPENROUTER_API_KEY` | vacío | API key para OCR multimodal (si está vacía, OCR deshabilitado) |
| `OPENROUTER_MODEL` | `qwen/qwen3-vl-30b-a3b-instruct` | Modelo de visión |
| `MODEL_PATH` | `./model.pt` | Pesos YOLO |
| `DETECTION_CONFIDENCE` | `0.20` | Confianza mínima de detección |
| `OCR_MIN_CONFIDENCE` | `0.05` | Confianza mínima para disparar OCR |
| `ZEBRA_HOST` / `ZEBRA_PORT` | vacío / `9100` | Impresora Zebra (ZPL por TCP raw) |
| `PORT` | `8000` | Puerto del backend |
| `VITE_API_URL` | mismo origen | URL del backend para el frontend/APK |
| `VITE_BASE_PATH` | `/` | Subpath de despliegue (ej. `/ocrchasis/`) |

> En Docker Compose, `DATABASE_URL` se sobrescribe apuntando al servicio `db`.
> Las credenciales de la impresora Zebra y de OpenRouter se configuran por entorno; no están en el código.

---

## Reglas de validación (resumen)

1. **Detección**: YOLO filtra cajas por confianza y tamaño mínimo; descarta regiones demasiado alargadas.
2. **Clasificación IA**: el OCR distingue MOTOR (metal grabado) de ETIQUETA (papel/sticker) y FONDO; solo MOTOR continúa como serial.
3. **Post-procesamiento OCR**: descarta textos basura (>30 caracteres, repetitivos o solo numéricos).
4. **Match exacto**: la comparación entre el serial del motor y la etiqueta/código de barras es exacta salvo espacios exteriores; mayúsculas, espacios internos y símbolos son significativos.
5. **Impresión**: cuando no coincide, la etiqueta se genera siempre con el número de motor (fuente de verdad), en PDF o directo a Zebra.

El detalle completo y los diagramas de cada flujo están en [`diagrama.md`](./diagrama.md).

---

## Seguridad y buenas prácticas

- **Sin secretos versionados**: `.env` está en `.gitignore`; las plantillas usan placeholders. Revisar `backend/.env.example` y las variables de cada entorno.
- **Datos de runtime fuera de git**: uploads, outputs, dist, modelos `.pt` y artefactos de build están ignorados.
- **Despliegue**: usar HTTPS en producción (soporte de `SSL_CERTFILE` / `SSL_KEYFILE` en el CMD del Dockerfile) y restringir CORS según el entorno.

## Licencia

MIT © 2026 Alejandro Abeijón. Ver [`LICENSE`](./LICENSE).
