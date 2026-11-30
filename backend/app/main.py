import os
import sys
import signal
import time
import logging
from datetime import datetime
from pathlib import Path
import uvicorn
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy import text

# Ensure backend/ is on sys.path for imports
_backend_root = str(Path(__file__).resolve().parent.parent)
if _backend_root not in sys.path:
    sys.path.insert(0, _backend_root)

from app.config import UPLOAD_DIR, OUTPUT_DIR, FRONTEND_DIR, OPENROUTER_API_KEY, PORT
from app.database import engine, Base
from app.routers import inspect, process, sessions, results, streams, label, preview, rtsp, metrics
from app.services.video_processor import list_streams, stop_stream

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
log = logging.getLogger("motor-inspection")

app = FastAPI(title="Motor Inspection API", version="2.0.0")

_shutdown_flag = False


def _handle_signal(signum, frame):
    global _shutdown_flag
    if _shutdown_flag:
        return
    _shutdown_flag = True
    log.info(f"Señal {signum} recibida, apagando servidor...")


signal.signal(signal.SIGTERM, _handle_signal)
signal.signal(signal.SIGINT, _handle_signal)


class RequestLogMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        origin = request.headers.get("origin", "none")
        ua = request.headers.get("user-agent", "none")[:80]
        log.info(f"→ {request.method} {request.url.path} from {request.client.host} origin={origin} ua={ua}")
        try:
            response = await call_next(request)
        except Exception as e:
            log.error(f"✗ {request.method} {request.url.path} error={e}")
            raise
        log.info(f"← {request.method} {request.url.path} status={response.status_code}")
        return response


app.add_middleware(RequestLogMiddleware)

# El index.html NO debe cachearse: cada build cambia los hashes de los assets.
# Así el navegador siempre revalida y toma la última versión (evita 404 por caché).
class NoCacheIndexMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        if response.status_code == 200 and request.url.path in ("/", "/index.html"):
            response.headers["Cache-Control"] = "no-cache, no-store, must-revalidate"
            response.headers["Pragma"] = "no-cache"
            response.headers["Expires"] = "0"
        return response


app.add_middleware(NoCacheIndexMiddleware)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in [inspect, process, sessions, results, streams, label, preview, rtsp, metrics]:
    app.include_router(r.router)

os.makedirs(UPLOAD_DIR, exist_ok=True)
os.makedirs(OUTPUT_DIR, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=UPLOAD_DIR), name="uploads")
app.mount("/outputs", StaticFiles(directory=OUTPUT_DIR), name="outputs")


def _run_migrations(conn):
    migrations = [
        "ALTER TABLE inspection_records ADD COLUMN IF NOT EXISTS barcode_text VARCHAR",
        "ALTER TABLE inspection_records ADD COLUMN IF NOT EXISTS judged_text VARCHAR",
        "ALTER TABLE inspection_records ADD COLUMN IF NOT EXISTS barcode_validated BOOLEAN DEFAULT FALSE",
        "ALTER TABLE validation_sessions ADD COLUMN IF NOT EXISTS label_id VARCHAR",
        "ALTER TABLE validation_sessions ADD COLUMN IF NOT EXISTS motor_id VARCHAR",
        "ALTER TABLE validation_sessions ADD COLUMN IF NOT EXISTS label_image_url VARCHAR",
        "ALTER TABLE validation_sessions ADD COLUMN IF NOT EXISTS motor_image_url VARCHAR",
        "ALTER TABLE validation_sessions ADD COLUMN IF NOT EXISTS similarity DOUBLE PRECISION",
        "ALTER TABLE validation_sessions ADD COLUMN IF NOT EXISTS match_result BOOLEAN",
        "ALTER TABLE validation_sessions ADD COLUMN IF NOT EXISTS barcode_text VARCHAR",
        "ALTER TABLE validation_sessions ADD COLUMN IF NOT EXISTS judged_text VARCHAR",
        "ALTER TABLE validation_sessions ADD COLUMN IF NOT EXISTS ocr_text VARCHAR",
        "ALTER TABLE validation_sessions ADD COLUMN IF NOT EXISTS motor_text VARCHAR",
        "ALTER TABLE validation_sessions ADD COLUMN IF NOT EXISTS timings_json TEXT",
    ]
    for stmt in migrations:
        try:
            conn.execute(text(stmt))
            conn.commit()
            log.info("Migration OK: %s", stmt[:60])
        except Exception:
            conn.rollback()


@app.on_event("startup")
def on_startup():
    if not OPENROUTER_API_KEY:
        log.warning("OPENROUTER_API_KEY no configurada — OCR deshabilitado")

    log.info("Data dirs: UPLOAD_DIR=%s  OUTPUT_DIR=%s", UPLOAD_DIR, OUTPUT_DIR)
    if os.path.isdir(OUTPUT_DIR):
        n = len(list(Path(OUTPUT_DIR).iterdir()))
        log.info("OUTPUT_DIR tiene %d entradas previas (historial persistido)", n)
    else:
        log.info("OUTPUT_DIR no existe aún — se creará al procesar")

    for attempt in range(10):
        try:
            with engine.connect() as conn:
                conn.execute(text("SELECT 1"))
                Base.metadata.create_all(bind=engine)
                _run_migrations(conn)
            log.info("Database connected and tables ready")
            break
        except Exception as e:
            log.warning(f"Database not available (attempt {attempt+1}/10): {e}")
            if attempt < 9:
                time.sleep(2)
            else:
                log.error("Database unreachable after 10 attempts")


@app.on_event("shutdown")
def on_shutdown():
    log.info("Apagando workers y streams...")
    for s in list_streams():
        stop_stream(s["stream_id"])
    log.info("Servidor detenido.")


@app.get("/api/v1/health")
def health():
    return {"status": "ok", "service": "motor-inspection-api"}


if os.path.isdir(FRONTEND_DIR):
    frontend_files = StaticFiles(directory=FRONTEND_DIR, html=True)
    app.mount("/", frontend_files, name="frontend")
else:
    log.info("FRONTEND_DIR (%s) no existe — omitiendo static mount (modo desarrollo)", FRONTEND_DIR)

if __name__ == "__main__":
    uvicorn.run(
        "app.main:app",
        host="0.0.0.0",
        port=PORT,
        reload=True,
        ssl_certfile=os.getenv("SSL_CERTFILE") or None,
        ssl_keyfile=os.getenv("SSL_KEYFILE") or None,
    )
