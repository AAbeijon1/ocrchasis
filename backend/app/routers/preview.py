import asyncio
import base64
import json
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
    timings: str = Form("{}"),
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

    t_req = time.perf_counter()
    try:
        timings_data = json.loads(timings) if timings else {}
        if not isinstance(timings_data, dict):
            timings_data = {}
    except Exception:
        timings_data = {}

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
            timings_json=json.dumps(timings_data) if timings_data else None,
        )
        db.add(session)
        db.commit()
        # NG: imprimir la etiqueta con el NÚMERO DE MOTOR (fuente de verdad),
        # no con el texto de la etiqueta mala.
        printed = False
        if match is False:
            try:
                from app.services.zebra_print import print_zebra_label
                t_print = time.perf_counter()
                printed = print_zebra_label(motor_text, motor_text)
                timings_data["impresion_ms"] = round(
                    (time.perf_counter() - t_print) * 1000, 1
                )
            except Exception as pe:
                log.warning("manual_save print failed: %s", pe)
        server_ms = round((time.perf_counter() - t_req) * 1000, 1)
        timings_data["flow"] = timings_data.get("flow") or "manual"
        try:
            client_total = float(timings_data.get("total_ms") or 0)
        except (TypeError, ValueError):
            client_total = 0.0
        try:
            print_ms = float(timings_data.get("impresion_ms") or 0)
        except (TypeError, ValueError):
            print_ms = 0.0
        timings_data["server_ms"] = server_ms
        # Guardado = trabajo de servidor (decodificar, persisitir, subir) sin impresión.
        timings_data["guardado_ms"] = round(max(0.0, server_ms - print_ms), 1)
        timings_data["total_ms"] = round(client_total + server_ms, 1)
        try:
            session.timings_json = json.dumps(timings_data)
            db.commit()
        except Exception as te:
            log.warning("manual_save timings update failed: %s", te)
        return {
            "success": True, "session_id": session_id,
            "motor_text": motor_text, "etiqueta_text": etiqueta_text,
            "match": match, "similarity": similarity,
            "motor_image_url": build_image_url(str(out_dir / "motor.jpg")),
            "etiqueta_image_url": build_image_url(str(out_dir / "etiqueta.jpg")),
            "do_print": (match is False),
            "printed": printed,
            "timings": timings_data,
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
