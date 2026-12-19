import json
import logging
import shutil
import os
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import InspectionRecord
from app.schemas import (
    InspectionResponse, InspectionResult, DetectionResult,
    ValidateRequest,
)
from app.config import OUTPUT_DIR
from app.services.router_helpers import build_image_url, get_detections, compute_match_info

log = logging.getLogger("motor-inspection")
router = APIRouter(prefix="/api/v1", tags=["inspection"])


@router.get("/results/history")
def list_history(db: Session = Depends(get_db)):
    try:
        records = (
            db.query(InspectionRecord)
            .order_by(InspectionRecord.timestamp.desc())
            .limit(50)
            .all()
        )
        if records:
            results = []
            for rec in records:
                dets = json.loads(rec.detections_json) if rec.detections_json else []
                results.append({
                    "id": rec.id,
                    "timestamp": rec.timestamp.isoformat() if rec.timestamp else None,
                    "source": rec.source, "detections": dets,
                    "chasis_text": rec.chasis_text, "label_text": rec.label_text,
                    "match_status": rec.match_status, "confidence": rec.confidence,
                    "processing_time_ms": rec.processing_time_ms,
                    "image_url": build_image_url(rec.image_path),
                    "json_url": ("/" + os.path.relpath(rec.json_path, OUTPUT_DIR).replace("\\", "/")) if rec.json_path else None,
                    "match_info": compute_match_info(dets),
                })
            return {"success": True, "results": results}
    except Exception as e:
        log.warning(f"DB history query failed, falling back to files: {e}")
    out_dir = Path(OUTPUT_DIR)
    if not out_dir.exists():
        return {"success": True, "results": []}
    entries = []
    for folder in sorted(out_dir.iterdir(), key=lambda p: p.name, reverse=True):
        if folder.is_dir():
            result_json = folder / "result.json"
            if result_json.exists():
                try:
                    data = json.loads(result_json.read_text(encoding="utf-8"))
                    if "match_info" not in data:
                        dets = get_detections(data)
                        mi = compute_match_info(dets)
                        if mi:
                            data["match_info"] = mi
                    entries.append(data)
                except:
                    pass
            else:
                frames = sorted(folder.glob("frame_*.jpg"))
                if frames:
                    entries.append({
                        "id": folder.name, "source": folder.name,
                        "timestamp": datetime.fromtimestamp(folder.stat().st_mtime, tz=timezone.utc).isoformat(),
                        "frames_saved": len(frames), "output_dir": f"/outputs/{folder.name}",
                        "frames": [{"frame_number": 0, "image_url": f"/outputs/{folder.name}/{f.name}", "detections": []} for f in frames],
                    })
    return {"success": True, "results": entries[:50]}


@router.get("/results/{record_id}")
def get_history_item(record_id: str, db: Session = Depends(get_db)):
    try:
        rec = db.query(InspectionRecord).filter(InspectionRecord.id == record_id).first()
        if rec:
            dets = json.loads(rec.detections_json) if rec.detections_json else []
            return {"success": True, "data": {
                "id": rec.id,
                "timestamp": rec.timestamp.isoformat() if rec.timestamp else None,
                "source": rec.source, "detections": dets,
                "chasis_text": rec.chasis_text, "label_text": rec.label_text,
                "match_status": rec.match_status, "confidence": rec.confidence,
                "processing_time_ms": rec.processing_time_ms,
                "image_url": build_image_url(rec.image_path),
                "json_url": ("/" + os.path.relpath(rec.json_path, OUTPUT_DIR).replace("\\", "/")) if rec.json_path else None,
                "match_info": compute_match_info(dets),
            }}
    except Exception as e:
        log.warning(f"DB get_history_item failed, falling back to files: {e}")
    for folder in Path(OUTPUT_DIR).iterdir():
        if folder.is_dir() and folder.name == record_id:
            result_json = folder / "result.json"
            if result_json.exists():
                data = json.loads(result_json.read_text(encoding="utf-8"))
                if "match_info" not in data:
                    dets = get_detections(data)
                    mi = compute_match_info(dets)
                    if mi:
                        data["match_info"] = mi
                return {"success": True, "data": data}
            frames = sorted(folder.glob("frame_*.jpg"))
            if frames:
                return {"success": True, "data": {
                    "id": record_id,
                    "frames": [{"image_url": f"/outputs/{record_id}/{f.name}"} for f in frames],
                    "output_dir": f"/outputs/{record_id}",
                }}
    raise HTTPException(404, "Record not found")


@router.post("/results/clear")
def clear_history(db: Session = Depends(get_db)):
    try:
        db.query(InspectionRecord).delete()
        db.commit()
    except Exception as e:
        log.warning(f"DB clear failed: {e}")
    out_dir = Path(OUTPUT_DIR)
    if out_dir.exists():
        for folder in out_dir.iterdir():
            if folder.is_dir():
                shutil.rmtree(str(folder))
    return {"success": True}


@router.post("/validate")
def validate_history(req: ValidateRequest, db: Session = Depends(get_db)):
    target_class = "netiqueta" if req.class_ == "nmotor" else "nmotor"
    matches = []
    try:
        records = (
            db.query(InspectionRecord)
            .order_by(InspectionRecord.timestamp.desc())
            .limit(200)
            .all()
        )
        for rec in records:
            if not rec.detections_json:
                continue
            raw = json.loads(rec.detections_json)
            dets = raw if (raw and isinstance(raw[0], dict) and "class_name" in raw[0]) else []
            if not dets:
                for f in raw:
                    dets.extend(f.get("detections") or [])
            for d in dets:
                if d.get("class_name") == target_class and d.get("ocr_text"):
                    sim = SequenceMatcher(None, req.text, d["ocr_text"]).ratio()
                    if sim >= req.threshold:
                        img_url = build_image_url(rec.image_path)
                        matches.append({
                            "ocr_text": d["ocr_text"], "similarity": round(sim, 4),
                            "source": rec.source or rec.id, "image_url": img_url,
                        })
    except Exception as e:
        log.warning(f"DB validate query failed, falling back to files: {e}")
    if not matches:
        out_dir = Path(OUTPUT_DIR)
        if out_dir.exists():
            for folder in sorted(out_dir.iterdir(), key=lambda p: p.name, reverse=True)[:200]:
                if not folder.is_dir():
                    continue
                result_json = folder / "result.json"
                if not result_json.exists():
                    continue
                try:
                    data = json.loads(result_json.read_text(encoding="utf-8"))
                    dets = get_detections(data)
                    img_file = next(folder.glob("frame*.jpg"), None)
                    img_url = f"/outputs/{folder.name}/{img_file.name}" if img_file else None
                    for d in dets:
                        if d.get("class_name") == target_class and d.get("ocr_text"):
                            sim = SequenceMatcher(None, req.text, d["ocr_text"]).ratio()
                            if sim >= req.threshold:
                                matches.append({
                                    "ocr_text": d["ocr_text"], "similarity": round(sim, 4),
                                    "source": data.get("source", folder.name), "image_url": img_url,
                                })
                except:
                    pass
    return {"success": True, "matches": matches[:50], "match_count": len(matches[:50])}


@router.get("/results", response_model=InspectionResponse)
def get_results(skip: int = Query(0, ge=0), limit: int = Query(50, ge=1, le=200), db: Session = Depends(get_db)):
    records = (
        db.query(InspectionRecord)
        .order_by(InspectionRecord.timestamp.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    results = []
    for rec in records:
        dets = [DetectionResult(**d) for d in (json.loads(rec.detections_json) if rec.detections_json else [])]
        results.append(InspectionResult(
            id=rec.id, timestamp=rec.timestamp, source=rec.source,
            stream_id=rec.stream_id,
            image_url=f"/outputs/{rec.id}/frame.jpg" if rec.image_path else None,
            detections=dets, chasis_text=rec.chasis_text, label_text=rec.label_text,
            match_status=rec.match_status, confidence=rec.confidence,
            processing_time_ms=rec.processing_time_ms,
        ))
    return InspectionResponse(success=True, data=results)


@router.get("/debug/test-detect")
def debug_test_detect():
    import cv2
    from app.services.yolo_detector import detect
    from app.config import DETECTION_CONFIDENCE, MODEL_PATH
    test_folder = Path(os.getenv("TEST_DETECT_DIR", "uploads"))
    images = sorted(test_folder.glob("*.jpeg"))[:5]
    results = []
    for p in images:
        frame = cv2.imread(str(p))
        if frame is None:
            results.append({"file": p.name, "error": "cv2.imread failed"})
            continue
        bboxes = detect(frame)
        nmotor = [b for b in bboxes if b.label == "nmotor"]
        results.append({
            "file": p.name, "img_shape": list(frame.shape),
            "all_bboxes": [{"label": b.label, "conf": b.confidence} for b in bboxes],
            "nmotor_count": len(nmotor),
        })
    return {
        "model_path": str(Path(MODEL_PATH).resolve()),
        "detection_confidence": DETECTION_CONFIDENCE,
        "results": results,
    }
