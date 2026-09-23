import asyncio
import base64
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, File, UploadFile

from app.config import DETECTION_CONFIDENCE

router = APIRouter(prefix="/api/v1", tags=["preview"])

# El preview envía frames a ~640px (baja resolución) → umbral más permisivo
# para netiqueta que para nmotor (que detecta perfecto).
_TARGET_CONFIDENCE = {
    "nmotor": DETECTION_CONFIDENCE,
    "netiqueta": 0.08,
}

# Aliases para tolerar clientes viejos que mandan 'motor'/'etiqueta'.
_TARGET_ALIASES = {
    "motor": "nmotor",
    "etiqueta": "netiqueta",
}

_model = None
_model_lock = threading.Lock()


def _get_model():
    """Modelo compartido (no thread-local) para el preview: se carga una sola vez."""
    global _model
    if _model is None:
        with _model_lock:
            if _model is None:
                from ultralytics import YOLO
                from app.config import MODEL_PATH

                _model = YOLO(str(Path(MODEL_PATH).resolve()))
    return _model


def _detect_frame(jpeg_bytes: bytes, target: str) -> list[dict]:
    """Decodifica el JPEG, corre YOLO y devuelve boxes de la clase objetivo."""
    target = _TARGET_ALIASES.get(target, target)
    img = cv2.imdecode(np.frombuffer(jpeg_bytes, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return []

    model = _get_model()
    with _model_lock:
        results = model(img, conf=_TARGET_CONFIDENCE.get(target, DETECTION_CONFIDENCE), verbose=False)

    dets = []
    if results and results[0].boxes is not None:
        r = results[0]
        for box, cls_id, conf in zip(r.boxes.xyxy, r.boxes.cls, r.boxes.conf):
            label = model.names[int(cls_id.item())]
            if label != target:
                continue
            x1, y1, x2, y2 = map(int, box.tolist())
            dets.append({
                "class_name": label,
                "x1": x1,
                "y1": y1,
                "x2": x2,
                "y2": y2,
                "confidence": round(float(conf), 4),
            })
    return dets


@router.post("/preview/read-motor")
async def read_motor_preview(file: UploadFile = File(...)):
    """Lee el número del motor (OCR) SIN guardar registro. Gate del botón de captura."""
    image_bytes = await file.read()
    frame = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        return {"success": False, "motor_text": ""}
    from app.services.yolo_detector import detect
    from app.services.openrouter_ocr import inspect_bbox

    bboxes = detect(frame, class_conf={"netiqueta": 0.20})
    nmotor_dets = [b for b in bboxes if b.label == "nmotor"]
    if not nmotor_dets:
        return {"success": False, "motor_text": ""}
    best = max(nmotor_dets, key=lambda b: b.confidence)
    result = inspect_bbox(frame, best.model_dump())
    motor_text = result["motor_number"] if result["is_motor"] else ""
    return {"success": bool(motor_text), "motor_text": motor_text}


@router.websocket("/preview/stream")
async def preview_stream(ws: WebSocket):
    """WS real-time: el cliente manda frames y el motor de inspección responde estado.

    Mensajes entrantes: {frame: base64jpeg} (u opcional {cmd:'reset'}).
    Respuesta: snapshot del InspectionEngine (phase, message, motor_text, match, boxes, ...).
    """
    from app.services.inspection_engine import get_engine

    engine = get_engine()
    await ws.accept()
    # estado inicial al conectar (para retomar un motor ya leído sin perderlo)
    await ws.send_json(engine._snapshot())
    try:
        while True:
            data = await ws.receive_json()
            cmd = data.get("cmd")
            if cmd == "reset":
                engine.reset()
                await ws.send_json(engine._snapshot())
                continue
            if cmd == "confirm_motor":
                engine.confirm_motor()
                await ws.send_json(engine._snapshot())
                continue
            if cmd == "reject_motor":
                engine.reject_motor()
                await ws.send_json(engine._snapshot())
                continue
            frame_b64 = data.get("frame", "")
            if frame_b64:
                try:
                    jpeg = base64.b64decode(frame_b64)
                except Exception:
                    jpeg = None
            else:
                jpeg = None
            if not jpeg:
                await ws.send_json(engine._snapshot())
                continue
            img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
            if img is None:
                await ws.send_json(engine._snapshot())
                continue
            snap = await asyncio.to_thread(engine.submit_frame, img)
            await ws.send_json(snap)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await ws.send_json({"error": str(e), "phase": "ERROR"})
        except Exception:
            pass


@router.websocket("/preview/detect")
async def preview_detect(ws: WebSocket):
    """WS: recibe {frame: base64jpeg, target: 'nmotor'|'netiqueta'}, responde {detections, latency_ms}."""
    await ws.accept()
    try:
        while True:
            data = await ws.receive_json()
            frame_b64 = data.get("frame", "")
            target = data.get("target", "nmotor")
            if frame_b64:
                try:
                    jpeg = base64.b64decode(frame_b64)
                except Exception:
                    jpeg = None
            else:
                jpeg = None

            if not jpeg:
                await ws.send_json({"detections": [], "latency_ms": 0})
                continue

            t0 = time.perf_counter()
            dets = await asyncio.to_thread(_detect_frame, jpeg, target)
            latency = round((time.perf_counter() - t0) * 1000, 1)
            await ws.send_json({"detections": dets, "latency_ms": latency})
    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await ws.send_json({"error": str(e), "detections": []})
        except Exception:
            pass
