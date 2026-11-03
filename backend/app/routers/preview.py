import asyncio
import base64
import logging
import threading
import time
from pathlib import Path

import cv2
import numpy as np
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, File, UploadFile, Form

from app.config import DETECTION_CONFIDENCE

log = logging.getLogger("motor-inspection")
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


@router.post("/preview/manual-read")
async def manual_read(file: UploadFile = File(...), kind: str = Form("motor")):
    """OCR manual: recibe el crop del recuadro (motor o etiqueta) y lo manda
    directo a OpenRouter, sin detección YOLO. kind: 'motor' | 'etiqueta'."""
    image_bytes = await file.read()
    frame = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        return {"success": False, "text": ""}
    h, w = frame.shape[:2]
    bbox = {"x1": 0, "y1": 0, "x2": w, "y2": h}
    try:
        if kind == "etiqueta":
            from app.services.openrouter_ocr import read_label_text
            text = read_label_text(frame, bbox)
        else:
            from app.services.openrouter_ocr import read_motor_number
            text = read_motor_number(frame, bbox)
        return {"success": bool(text), "text": text}
    except Exception as e:
        log.warning("manual_read error: %s", e)
        return {"success": False, "text": ""}


@router.post("/preview/manual-save")
async def manual_save(
    motor_file: UploadFile = File(...),
    etiqueta_file: UploadFile = File(...),
    motor_text: str = Form(""),
    etiqueta_text: str = Form(""),
):
    """Persiste una sesión manual (motor + etiqueta leídos por OpenRouter)."""
    import uuid
    from pathlib import Path
    from datetime import datetime, timezone
    from difflib import SequenceMatcher

    from app.config import OUTPUT_DIR
    from app.database import SessionLocal
    from app.models import InspectionRecord, ValidationSession
    from app.services.router_helpers import build_image_url

    motor_bytes = await motor_file.read()
    etiqueta_bytes = await etiqueta_file.read()
    motor_img = cv2.imdecode(np.frombuffer(motor_bytes, np.uint8), cv2.IMREAD_COLOR)
    etiqueta_img = cv2.imdecode(np.frombuffer(etiqueta_bytes, np.uint8), cv2.IMREAD_COLOR)
    if motor_img is None or etiqueta_img is None:
        return {"success": False, "error": "Imágenes inválidas"}

    motor_text = motor_text.strip()
    etiqueta_text = etiqueta_text.strip()
    if not motor_text or not etiqueta_text:
        return {"success": False, "error": "Falta el texto del motor o etiqueta"}

    from app.services.match_service import compute_match
    res = compute_match(motor_text, etiqueta_text)
    similarity = res["similarity"]
    match = res["match"]

    record_id = str(uuid.uuid4())
    out_dir = Path(OUTPUT_DIR) / record_id
    out_dir.mkdir(parents=True, exist_ok=True)
    cv2.imwrite(str(out_dir / "motor.jpg"), motor_img)
    cv2.imwrite(str(out_dir / "etiqueta.jpg"), etiqueta_img)

    now = datetime.now(timezone.utc)
    db = SessionLocal()
    try:
        session_id = str(uuid.uuid4())
        src = f"manual_{session_id[:8]}"
        motor_record = InspectionRecord(
            id=str(uuid.uuid4()), timestamp=now, source=src,
            image_path=str(out_dir / "motor.jpg"),
            chasis_text=motor_text, match_status=match,
        )
        etiqueta_record = InspectionRecord(
            id=str(uuid.uuid4()), timestamp=now, source=src,
            image_path=str(out_dir / "etiqueta.jpg"),
            label_text=etiqueta_text, barcode_text="",
            judged_text=etiqueta_text, match_status=match,
        )
        db.add(motor_record)
        db.add(etiqueta_record)
        db.flush()
        session = ValidationSession(
            id=session_id, timestamp=now, source=src,
            label_id=etiqueta_record.id, motor_id=motor_record.id,
            barcode_text="", judged_text=etiqueta_text, ocr_text=etiqueta_text,
            motor_text=motor_text, match_result=match, similarity=similarity,
            label_image_url=build_image_url(str(out_dir / "etiqueta.jpg")),
            motor_image_url=build_image_url(str(out_dir / "motor.jpg")),
        )
        db.add(session)
        db.commit()
        # NG: imprimir la etiqueta con el NÚMERO DE MOTOR (fuente de verdad),
        # no con el texto de la etiqueta mala.
        printed = False
        if match is False:
            from app.services.zebra_print import print_zebra_label
            printed = print_zebra_label(motor_text, motor_text)
        return {
            "success": True, "session_id": session_id,
            "motor_text": motor_text, "etiqueta_text": etiqueta_text,
            "match": match, "similarity": similarity,
            "motor_image_url": build_image_url(str(out_dir / "motor.jpg")),
            "etiqueta_image_url": build_image_url(str(out_dir / "etiqueta.jpg")),
            "do_print": (match is False),
            "printed": printed,
        }
    except Exception as e:
        db.rollback()
        log.warning("manual_save failed: %s", e)
        return {"success": False, "error": str(e)}
    finally:
        db.close()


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
