import uuid
import time
import os
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from difflib import SequenceMatcher

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException
from sqlalchemy.orm import Session
import cv2
import numpy as np

from app.database import get_db
from app.models import InspectionRecord
from app.schemas import (
    InspectionResponse, InspectionResult, DetectionResult,
    LabelInspectResult, LabelInspectResponse, BoundingBox,
)
from app.config import UPLOAD_DIR, OUTPUT_DIR, DETECTION_CONFIDENCE, OCR_MIN_CONFIDENCE
from app.services.yolo_detector import detect
from app.services.barcode_service import leer_barcode, leer_barcode_roi
from app.services.openrouter_ocr import judge_barcode
from app.services.router_helpers import is_video, draw_annotations

log = logging.getLogger("motor-inspection")
router = APIRouter(prefix="/api/v1", tags=["inspection"])


@router.post("/inspect", response_model=InspectionResponse)
async def inspect_image(file: UploadFile = File(...), db: Session = Depends(get_db)):
    start = time.perf_counter()
    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(400, "Empty file")
    record_id = str(uuid.uuid4())
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    ext = Path(file.filename or "image.jpg").suffix or ".jpg"
    file_path = os.path.join(UPLOAD_DIR, f"{record_id}{ext}")
    with open(file_path, "wb") as f:
        f.write(image_bytes)
    if is_video(file.filename or ""):
        cap = cv2.VideoCapture(file_path)
        if not cap.isOpened():
            raise HTTPException(400, "Could not open video file")
        ret, frame = cap.read()
        cap.release()
        if not ret:
            raise HTTPException(400, "Could not read any frame from video")
    else:
        frame = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise HTTPException(400, "Invalid image file")
    bboxes = detect(frame, class_conf={"netiqueta": 0.20})
    if not bboxes:
        raise HTTPException(400, "No detections found in frame")
    nmotor_dets = [b for b in bboxes if b.label == "nmotor"]
    netiqueta_dets = [b for b in bboxes if b.label == "netiqueta"]
    log.info(f"inspect_image: nmotor={len(nmotor_dets)}, netiqueta={len(netiqueta_dets)}")
    if not nmotor_dets and not netiqueta_dets:
        raise HTTPException(400, "No nmotor or netiqueta detections found")
    detections = []
    if nmotor_dets:
        best = max(nmotor_dets, key=lambda b: b.confidence)
        log.info(f"inspect_image: best nmotor conf={best.confidence:.4f}")
        do_ocr = best.confidence >= OCR_MIN_CONFIDENCE
        if do_ocr:
            log.info("inspect_image: nmotor INSPECT YES (conf >= %s)", OCR_MIN_CONFIDENCE)
            from app.services.openrouter_ocr import inspect_bbox
            result = inspect_bbox(frame, best.model_dump())
            is_motor = result["is_motor"]
            nmotor_text = result["motor_number"] if is_motor else ""
            log.info("inspect_image: nmotor is_motor=%s, ocr='%s'", is_motor, nmotor_text)
        else:
            log.info("inspect_image: nmotor INSPECT SKIPPED (conf < %s)", OCR_MIN_CONFIDENCE)
            is_motor = False
            nmotor_text = ""
        detections.append(DetectionResult(class_name="nmotor", bbox=best, ocr_text=nmotor_text))
    else:
        nmotor_text = ""
    if netiqueta_dets:
        best_net = max(netiqueta_dets, key=lambda b: b.confidence)
        log.info(f"inspect_image: best netiqueta conf={best_net.confidence:.4f}")
        from app.services.openrouter_ocr import read_label_text
        label_text = read_label_text(frame, best_net.model_dump())
        log.info("inspect_image: netiqueta ocr='%s'", label_text)
        detections.append(DetectionResult(class_name="netiqueta", bbox=best_net, ocr_text=label_text))
        netiqueta_text = label_text
    else:
        netiqueta_text = ""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out_dir = Path(OUTPUT_DIR) / record_id
    out_dir.mkdir(parents=True, exist_ok=True)
    img_out = draw_annotations(frame.copy(), detections)
    cv2.imwrite(str(out_dir / "frame.jpg"), img_out)
    match = None
    if nmotor_text and netiqueta_text:
        a = nmotor_text.replace(" ", "").replace("\t", "")
        b = netiqueta_text.replace(" ", "").replace("\t", "")
        match = SequenceMatcher(None, a, b).ratio() >= 0.85
    elapsed = round((time.perf_counter() - start) * 1000, 1)
    confidence = None
    if nmotor_dets:
        confidence = max(nmotor_dets, key=lambda b: b.confidence).confidence
    elif netiqueta_dets:
        confidence = max(netiqueta_dets, key=lambda b: b.confidence).confidence
    result_data = {
        "id": record_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": file.filename,
        "match_status": match,
        "processing_time_ms": elapsed,
        "detections": [d.model_dump() for d in detections],
    }
    with open(out_dir / "result.json", "w", encoding="utf-8") as f:
        json.dump(result_data, f, indent=2, ensure_ascii=False)
    record = InspectionRecord(
        id=record_id, source=file.filename,
        image_path=str(out_dir / "frame.jpg"), json_path=str(out_dir / "result.json"),
        detections_json=json.dumps(result_data["detections"]),
        chasis_text=nmotor_text, label_text=netiqueta_text,
        match_status=match, confidence=confidence, processing_time_ms=elapsed,
    )
    db.add(record)
    db.commit()
    return InspectionResponse(success=True, data=InspectionResult(
        id=record_id, timestamp=record.timestamp, source=file.filename,
        image_url=f"/outputs/{record_id}/frame.jpg", json_url=f"/outputs/{record_id}/result.json",
        detections=detections, chasis_text=nmotor_text, label_text=netiqueta_text,
        match_status=match, confidence=record.confidence, processing_time_ms=elapsed,
    ))


@router.post("/inspect-label", response_model=LabelInspectResponse)
async def inspect_label(file: UploadFile = File(...), db: Session = Depends(get_db)):
    start = time.perf_counter()
    image_bytes = await file.read()
    if not image_bytes:
        raise HTTPException(400, "Empty file")
    record_id = str(uuid.uuid4())
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    ext = Path(file.filename or "image.jpg").suffix or ".jpg"
    file_path = os.path.join(UPLOAD_DIR, f"{record_id}{ext}")
    with open(file_path, "wb") as f:
        f.write(image_bytes)
    frame = cv2.imdecode(np.frombuffer(image_bytes, np.uint8), cv2.IMREAD_COLOR)
    if frame is None:
        raise HTTPException(400, "Invalid image file")
    bboxes = detect(frame, class_conf={"netiqueta": 0.20})
    netiqueta_dets = [b for b in bboxes if b.label == "netiqueta"]
    log.info(f"inspect_label: netiqueta={len(netiqueta_dets)}")
    label_bbox = None
    if netiqueta_dets:
        label_bbox = max(netiqueta_dets, key=lambda b: b.confidence).model_dump()

    barcode_text = None
    if label_bbox:
        barcode_text = leer_barcode_roi(frame, label_bbox)
    if not barcode_text:
        barcode_text = leer_barcode(frame, timeout=1.0)
    log.info(f"inspect_label: barcode='{barcode_text}'")
    ocr_text = ""
    if label_bbox:
        from app.services.openrouter_ocr import read_label_text
        ocr_text = read_label_text(frame, label_bbox)
        log.info(f"inspect_label: ocr='{ocr_text}'")
    judged_text = barcode_text or ""
    barcode_validated = False
    if barcode_text and ocr_text:
        a = barcode_text.replace(" ", "").replace("\t", "")
        b = ocr_text.replace(" ", "").replace("\t", "")
        if a == b or (len(a) > 0 and a in b):
            judged_text = barcode_text
            barcode_validated = True
            log.info("inspect_label: barcode matches OCR, validated")
        else:
            if label_bbox:
                judged_text = judge_barcode(frame, label_bbox, barcode_text, ocr_text)
                judged_clean = judged_text.replace(" ", "").replace("\t", "")
                barcode_validated = (judged_clean == a) or (a in judged_clean)
                log.info(f"inspect_label: judge='{judged_text}', validated={barcode_validated}")
            else:
                barcode_validated = False
    elif barcode_text and not ocr_text:
        judged_text = barcode_text
        barcode_validated = True
        log.info("inspect_label: only barcode, validated")
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    out_dir = Path(OUTPUT_DIR) / record_id
    out_dir.mkdir(parents=True, exist_ok=True)
    detections = []
    img_out = frame.copy()
    if label_bbox:
        detections.append(DetectionResult(
            class_name="netiqueta", bbox=BoundingBox(**label_bbox), ocr_text=ocr_text,
        ))
        b = label_bbox
        cv2.rectangle(img_out, (b["x1"], b["y1"]), (b["x2"], b["y2"]), (255, 128, 0), 3)
        cv2.putText(img_out, f"netiqueta {b['confidence']:.2f}", (b["x1"], max(b["y1"] - 8, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (255, 128, 0), 2)
    if barcode_text:
        cv2.putText(img_out, f"BARCODE: {barcode_text}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    cv2.imwrite(str(out_dir / "frame.jpg"), img_out)
    elapsed = round((time.perf_counter() - start) * 1000, 1)
    result_data = {
        "id": record_id, "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": file.filename, "barcode_text": barcode_text, "ocr_text": ocr_text,
        "judged_text": judged_text, "barcode_validated": barcode_validated,
        "processing_time_ms": elapsed, "detections": [d.model_dump() for d in detections],
    }
    with open(out_dir / "result.json", "w", encoding="utf-8") as f:
        json.dump(result_data, f, indent=2, ensure_ascii=False)
    record = InspectionRecord(
        id=record_id, source=file.filename,
        image_path=str(out_dir / "frame.jpg"), json_path=str(out_dir / "result.json"),
        detections_json=json.dumps(result_data["detections"]),
        label_text=ocr_text, barcode_text=barcode_text, judged_text=judged_text,
        barcode_validated=barcode_validated, confidence=None, processing_time_ms=elapsed,
    )
    db.add(record)
    db.commit()
    return LabelInspectResponse(success=True, data=LabelInspectResult(
        id=record_id, barcode_text=barcode_text, ocr_text=ocr_text,
        judged_text=judged_text, barcode_validated=barcode_validated,
        image_url=f"/outputs/{record_id}/frame.jpg", detections=detections,
    ))
