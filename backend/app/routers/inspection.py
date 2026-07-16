import uuid
import time
import os
import json
import threading
import queue
import logging
from datetime import datetime, timezone
from pathlib import Path
import io
from difflib import SequenceMatcher

from fastapi import APIRouter, UploadFile, File, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from PIL import Image
import numpy as np
import cv2

from app.database import get_db, SessionLocal
from app.models import InspectionRecord, ValidationSession
from app.schemas import (
    InspectionResponse, InspectionResult, DetectionResult,
    StreamStartRequest, StreamInfo, StreamListResponse,
    ProcessVideoResponse, ProcessedFrame,
    AsyncProcessStartResponse, AsyncProcessPollResponse,
    ValidateRequest,
    LabelInspectResult, LabelInspectResponse,
    BoundingBox,
    SaveSessionRequest, SessionReportResponse, SessionReportItem,
    LabelPrintRequest,
)
from app.config import DETECTION_CONFIDENCE, OCR_MIN_CONFIDENCE
from app.services.yolo_detector import detect
from app.services.openrouter_ocr import extract_text, judge_barcode
from app.services.barcode_service import leer_barcode
from app.services.video_processor import (
    start_stream, stop_stream, get_stream, list_streams,
)
from app.config import UPLOAD_DIR, OUTPUT_DIR

log = logging.getLogger("motor-inspection")
router = APIRouter(prefix="/api/v1", tags=["inspection"])


VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".flv", ".wmv"}
PROCESS_QUEUE: queue.Queue = queue.Queue()
_QUEUE_WORKER_STARTED = False


def _is_video(filename: str) -> bool:
    return Path(filename).suffix.lower() in VIDEO_EXTENSIONS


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

    if _is_video(file.filename or ""):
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
    img_out = frame.copy()
    for d in detections:
        b = d.bbox
        color = (0, 255, 65) if d.class_name == "nmotor" else (255, 128, 0)
        cv2.rectangle(img_out, (b.x1, b.y1), (b.x2, b.y2), color, 3)
        cv2.putText(img_out, f"{d.class_name} {b.confidence:.2f}", (b.x1, max(b.y1 - 8, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        if d.ocr_text:
            for li, line in enumerate(d.ocr_text.split("\n")):
                ty = b.y2 + 24 + li * 22
                cv2.putText(img_out, line, (b.x1, ty),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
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
        id=record_id,
        source=file.filename,
        image_path=str(out_dir / "frame.jpg"),
        json_path=str(out_dir / "result.json"),
        detections_json=json.dumps(result_data["detections"]),
        chasis_text=nmotor_text,
        label_text=netiqueta_text,
        match_status=match,
        confidence=confidence,
        processing_time_ms=elapsed,
    )
    db.add(record)
    db.commit()

    result_out = InspectionResult(
        id=record_id,
        timestamp=record.timestamp,
        source=file.filename,
        image_url=f"/outputs/{record_id}/frame.jpg",
        json_url=f"/outputs/{record_id}/result.json",
        detections=detections,
        chasis_text=nmotor_text,
        label_text=netiqueta_text,
        match_status=match,
        confidence=record.confidence,
        processing_time_ms=elapsed,
    )
    return InspectionResponse(success=True, data=result_out)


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

    barcode_text = leer_barcode(frame)
    log.info(f"inspect_label: barcode='{barcode_text}'")

    bboxes = detect(frame, class_conf={"netiqueta": 0.20})
    netiqueta_dets = [b for b in bboxes if b.label == "netiqueta"]
    log.info(f"inspect_label: netiqueta={len(netiqueta_dets)}")

    ocr_text = ""
    label_bbox = None
    if netiqueta_dets:
        best_net = max(netiqueta_dets, key=lambda b: b.confidence)
        label_bbox = best_net.model_dump()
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
    img_out = frame.copy()
    detections = []
    if label_bbox:
        detections.append(DetectionResult(
            class_name="netiqueta",
            bbox=BoundingBox(**label_bbox),
            ocr_text=ocr_text,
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
        "id": record_id,
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "source": file.filename,
        "barcode_text": barcode_text,
        "ocr_text": ocr_text,
        "judged_text": judged_text,
        "barcode_validated": barcode_validated,
        "processing_time_ms": elapsed,
        "detections": [d.model_dump() for d in detections],
    }
    with open(out_dir / "result.json", "w", encoding="utf-8") as f:
        json.dump(result_data, f, indent=2, ensure_ascii=False)

    record = InspectionRecord(
        id=record_id,
        source=file.filename,
        image_path=str(out_dir / "frame.jpg"),
        json_path=str(out_dir / "result.json"),
        detections_json=json.dumps(result_data["detections"]),
        label_text=ocr_text,
        barcode_text=barcode_text,
        judged_text=judged_text,
        barcode_validated=barcode_validated,
        confidence=None,
        processing_time_ms=elapsed,
    )
    db.add(record)
    db.commit()

    return LabelInspectResponse(success=True, data=LabelInspectResult(
        id=record_id,
        barcode_text=barcode_text,
        ocr_text=ocr_text,
        judged_text=judged_text,
        barcode_validated=barcode_validated,
        image_url=f"/outputs/{record_id}/frame.jpg",
        detections=detections,
    ))


def _save_record_to_db(db: Session, record_id: str, source: str, out_dir: Path,
                        dets: list[DetectionResult], chasis_text: str | None,
                        confidence: float | None, elapsed: float | None):
    try:
        record = InspectionRecord(
            id=record_id,
            source=source,
            image_path=str(out_dir / "frame.jpg"),
            json_path=str(out_dir / "result.json"),
            detections_json=json.dumps([d.model_dump() for d in dets]),
            chasis_text=chasis_text,
            match_status=None,
            confidence=confidence,
            processing_time_ms=elapsed,
        )
        db.add(record)
        db.commit()
    except Exception as e:
        log.warning(f"DB save skipped: {e}")


def _build_image_url(image_path: str | None) -> str | None:
    if not image_path:
        return None
    rel = os.path.relpath(image_path, OUTPUT_DIR)
    return "/outputs/" + rel.replace("\\", "/")


def _get_detections(data_item):
    dets = data_item.get("detections")
    if dets is None:
        dets = []
        for f in data_item.get("frames") or []:
            dets.extend(f.get("detections") or [])
    return dets


def _compute_match_info(detections):
    nmotor_text = None
    net_text = None
    for d in detections:
        if d.get("class_name") == "nmotor" and d.get("ocr_text"):
            nmotor_text = d["ocr_text"]
        if d.get("class_name") == "netiqueta" and d.get("ocr_text"):
            net_text = d["ocr_text"]
    if nmotor_text and net_text:
        a = nmotor_text.replace(" ", "").replace("\t", "")
        b = net_text.replace(" ", "").replace("\t", "")
        sim = SequenceMatcher(None, a, b).ratio()
        return {
            "match": sim >= 0.85,
            "strong_match": sim >= 0.9,
            "similarity": round(sim, 4),
            "motor_text": nmotor_text,
            "label_text": net_text,
        }
    return None


IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp"}

# --- Async video processing state ---
_active_processes: dict[str, dict] = {}
_process_lock = threading.Lock()


def _process_window(frame: np.ndarray, bboxes: list, win_idx: int, out_dir: Path) -> ProcessedFrame | None:
    nmotor_dets = [b for b in bboxes if b.label == "nmotor"]
    if not nmotor_dets:
        return None
    best = max(nmotor_dets, key=lambda b: b.confidence)
    b = best

    do_ocr = b.confidence >= OCR_MIN_CONFIDENCE
    if do_ocr:
        log.info("window %s: INSPECT YES (conf=%.4f)", win_idx, b.confidence)
        from app.services.openrouter_ocr import inspect_bbox
        bbox_dict = b.model_dump() if hasattr(b, 'model_dump') else {
            "x1": b.x1, "y1": b.y1, "x2": b.x2, "y2": b.y2
        }
        result = inspect_bbox(frame, bbox_dict)
        is_motor = result["is_motor"]
        ocr_text = result["motor_number"] if is_motor else ""
        log.info("window %s: is_motor=%s, ocr='%s'", win_idx, is_motor, ocr_text)
    else:
        log.info("window %s: INSPECT SKIPPED (conf=%.4f < %s)", win_idx, b.confidence, OCR_MIN_CONFIDENCE)
        is_motor = False
        ocr_text = ""

    if not is_motor and do_ocr:
        log.info("window %s: FALSE POSITIVE, skipping", win_idx)
        return None

    img_out = frame.copy()
    cv2.rectangle(img_out, (b.x1, b.y1), (b.x2, b.y2), (0, 255, 65), 3)
    cv2.putText(img_out, f"nmotor {b.confidence:.2f}", (b.x1, max(b.y1 - 8, 20)),
                cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 65), 2)
    if ocr_text:
        for li, line in enumerate(ocr_text.split("\n")):
            ty = b.y2 + 24 + li * 22
            cv2.putText(img_out, line, (b.x1, ty),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

    fname = f"frame_{win_idx:04d}.jpg"
    cv2.imwrite(str(out_dir / fname), img_out)
    log.info("window %s: saved %s (ocr=%s)", win_idx, fname, do_ocr)

    txt_path = out_dir / "opencv.txt"
    with open(txt_path, "a", encoding="utf-8") as f:
        f.write(f"--- Window {win_idx} ---\n{ocr_text or ''}\n\n")

    dets = [DetectionResult(class_name="nmotor", bbox=b, ocr_text=ocr_text)]
    return ProcessedFrame(
        frame_number=win_idx,
        image_url=f"/outputs/{out_dir.name}/{fname}",
        detections=dets,
        ocr_text=ocr_text,
    )


def _start_queue_worker():
    global _QUEUE_WORKER_STARTED
    if _QUEUE_WORKER_STARTED:
        return
    _QUEUE_WORKER_STARTED = True

    def _loop():
        log.info("Queue worker started")
        while True:
            try:
                item = PROCESS_QUEUE.get()
                log.info(f"Queue got item: {item[0] if item else None}")
                if item is None:
                    break
                pid, vpath, out, fname, is_img = item
                _process_worker(pid, vpath, out, fname, is_img)
                log.info(f"Queue finished: {pid}")
            except Exception as e:
                log.error(f"Queue error: {e}", exc_info=True)

    t = threading.Thread(target=_loop, daemon=True)
    t.start()


def _process_worker(process_id: str, video_path: str, out_dir: Path, filename: str, is_image: bool):
    start = time.perf_counter()
    log.info(f"Worker {process_id} started: {filename}")
    try:
        import subprocess, sys, json as _json
        worker_script = Path(__file__).resolve().parent.parent / "process_worker.py"
        cmd = [
            sys.executable, str(worker_script),
            "--video_path", video_path,
            "--out_dir", str(out_dir),
            "--filename", filename,
            "--is_image", str(is_image),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        try:
            output = _json.loads(result.stdout) if result.stdout.strip() else {}
        except _json.JSONDecodeError:
            log.error(f"Worker stdout (len={len(result.stdout)}): {result.stdout[:300]}")
            log.error(f"Worker stderr: {result.stderr[:500]}")
            raise ValueError(f"Invalid JSON from worker: {result.stdout[:200]}")
        if output.get("error"):
            raise ValueError(f"Worker error: {output['error']}")
        if result.returncode != 0:
            raise ValueError(f"Worker failed (rc={result.returncode}):\n{result.stderr[:500]}")
        frames_data = output.get("frames", [])
        saved_count = output.get("frames_saved", 0)
        elapsed = round((time.perf_counter() - start) * 1000, 1)
        log.info(f"Worker {process_id} done in {elapsed}ms, frames_saved={saved_count}")

        with _process_lock:
            if process_id in _active_processes:
                info = _active_processes[process_id]
                info["done"] = True
                info["frames_processed"] = output.get("total_frames", 0)
                info["frames_saved"] = saved_count
                for fdata in frames_data:
                    f = ProcessedFrame(**fdata)
                    info["frames"].append(f)
                # Save result.json
                result_data = {
                    "id": process_id,
                    "source": filename,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "total_frames": output.get("total_frames", 0),
                    "frames_saved": saved_count,
                    "output_dir": f"/outputs/{out_dir.name}",
                    "frames": [f.model_dump() for f in info["frames"]],
                }
                with open(out_dir / "result.json", "w", encoding="utf-8") as f:
                    _json.dump(result_data, f, indent=2, ensure_ascii=False)

                try:
                    chasis_text = None
                    label_text = None
                    confidence = None
                    for fdata in result_data.get("frames") or []:
                        for d in fdata.get("detections") or []:
                            if d.get("class_name") == "nmotor" and d.get("ocr_text"):
                                chasis_text = d["ocr_text"]
                            if d.get("class_name") == "netiqueta" and d.get("ocr_text"):
                                label_text = d["ocr_text"]
                            bbox = d.get("bbox") or {}
                            conf = bbox.get("confidence")
                            if conf is not None and (confidence is None or conf > confidence):
                                confidence = conf
                    match_status = None
                    if chasis_text and label_text:
                        _a = chasis_text.replace(" ", "").replace("\t", "")
                        _b = label_text.replace(" ", "").replace("\t", "")
                        match_status = SequenceMatcher(None, _a, _b).ratio() >= 0.85
                    sdb = SessionLocal()
                    record = InspectionRecord(
                        id=process_id,
                        source=filename,
                        image_path=str(out_dir / "frame_0000.jpg") if saved_count else None,
                        json_path=str(out_dir / "result.json"),
                        detections_json=_json.dumps(result_data.get("frames", [])),
                        chasis_text=chasis_text,
                        label_text=label_text,
                        match_status=match_status,
                        confidence=confidence,
                        processing_time_ms=elapsed,
                    )
                    sdb.add(record)
                    sdb.commit()
                    sdb.close()
                except Exception as dbe:
                    log.warning(f"DB save in worker skipped: {dbe}")

    except Exception as e:
        log.error(f"Worker {process_id} error: {e}", exc_info=True)
        with _process_lock:
            if process_id in _active_processes:
                _active_processes[process_id]["error"] = str(e)
                _active_processes[process_id]["done"] = True


@router.get("/debug/test-detect")
def debug_test_detect():
    import cv2
    from app.services.yolo_detector import detect, get_model
    from app.config import DETECTION_CONFIDENCE, MODEL_PATH

    test_folder = Path("uploads")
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
            "file": p.name,
            "img_shape": list(frame.shape),
            "all_bboxes": [{"label": b.label, "conf": b.confidence} for b in bboxes],
            "nmotor_count": len(nmotor),
        })
    return {
        "model_path": str(Path(MODEL_PATH).resolve()),
        "detection_confidence": DETECTION_CONFIDENCE,
        "results": results,
    }


@router.post("/process-video", response_model=AsyncProcessStartResponse)
async def process_video_endpoint(file: UploadFile = File(...)):
    video_bytes = await file.read()
    if not video_bytes:
        raise HTTPException(400, "Empty file")

    process_id = str(uuid.uuid4())[:8]
    stem = Path(file.filename or "video.mp4").stem
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = Path(OUTPUT_DIR) / f"{stem}_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)

    file_ext = Path(file.filename or "file.jpg").suffix.lower()
    is_image = file_ext in IMAGE_EXTENSIONS

    video_path = os.path.join(UPLOAD_DIR, f"{process_id}{file_ext}")
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with open(video_path, "wb") as f:
        f.write(video_bytes)

    total = 1 if is_image else 0  # will be updated by worker

    info = {
        "process_id": process_id,
        "status": "starting",
        "done": False,
        "error": None,
        "total_frames": 0,
        "frames_processed": 0,
        "frames_saved": 0,
        "frames": [],
        "output_dir": f"/outputs/{out_dir.name}",
        "video_name": file.filename or "unknown",
    }
    with _process_lock:
        _active_processes[process_id] = info

    PROCESS_QUEUE.put((process_id, video_path, out_dir, file.filename or "unknown", is_image))
    _start_queue_worker()

    return AsyncProcessStartResponse(
        success=True,
        process_id=process_id,
        video_name=file.filename or "video.mp4",
        total_frames=total,
    )


@router.get("/process/{process_id}/poll", response_model=AsyncProcessPollResponse)
def poll_process(process_id: str):
    with _process_lock:
        info = _active_processes.get(process_id)
    if not info:
        raise HTTPException(404, "Process not found")
    return AsyncProcessPollResponse(
        success=True,
        process_id=process_id,
        done=info["done"],
        total_frames=info["total_frames"],
        frames_processed=info["frames_processed"],
        frames_saved=info["frames_saved"],
        output_dir=info.get("output_dir"),
        frames=info["frames"],
        error=info.get("error"),
        video_name=info.get("video_name"),
    )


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
                dets = []
                if rec.detections_json:
                    dets = json.loads(rec.detections_json)
                results.append({
                    "id": rec.id,
                    "timestamp": rec.timestamp.isoformat() if rec.timestamp else None,
                    "source": rec.source,
                    "detections": dets,
                    "chasis_text": rec.chasis_text,
                    "label_text": rec.label_text,
                    "match_status": rec.match_status,
                    "confidence": rec.confidence,
                    "processing_time_ms": rec.processing_time_ms,
                    "image_url": _build_image_url(rec.image_path),
                    "json_url": ("/" + os.path.relpath(rec.json_path, OUTPUT_DIR).replace("\\", "/")) if rec.json_path else None,
                    "match_info": _compute_match_info(dets),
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
                        dets = _get_detections(data)
                        mi = _compute_match_info(dets)
                        if mi:
                            data["match_info"] = mi
                    entries.append(data)
                except:
                    pass
            else:
                frames = sorted(folder.glob("frame_*.jpg"))
                if frames:
                    entries.append({
                        "id": folder.name,
                        "source": folder.name,
                        "timestamp": datetime.fromtimestamp(folder.stat().st_mtime, tz=timezone.utc).isoformat(),
                        "frames_saved": len(frames),
                        "output_dir": f"/outputs/{folder.name}",
                        "frames": [{"frame_number": 0, "image_url": f"/outputs/{folder.name}/{f.name}", "detections": []} for f in frames],
                    })
    return {"success": True, "results": entries[:50]}


@router.get("/results/{record_id}")
def get_history_item(record_id: str, db: Session = Depends(get_db)):
    try:
        rec = db.query(InspectionRecord).filter(InspectionRecord.id == record_id).first()
        if rec:
            dets = []
            if rec.detections_json:
                dets = json.loads(rec.detections_json)
            return {"success": True, "data": {
                "id": rec.id,
                "timestamp": rec.timestamp.isoformat() if rec.timestamp else None,
                "source": rec.source,
                "detections": dets,
                "chasis_text": rec.chasis_text,
                "label_text": rec.label_text,
                "match_status": rec.match_status,
                "confidence": rec.confidence,
                "processing_time_ms": rec.processing_time_ms,
                "image_url": _build_image_url(rec.image_path),
                "json_url": ("/" + os.path.relpath(rec.json_path, OUTPUT_DIR).replace("\\", "/")) if rec.json_path else None,
                "match_info": _compute_match_info(dets),
            }}
    except Exception as e:
        log.warning(f"DB get_history_item failed, falling back to files: {e}")

    for folder in Path(OUTPUT_DIR).iterdir():
        if folder.is_dir() and folder.name == record_id:
            result_json = folder / "result.json"
            if result_json.exists():
                data = json.loads(result_json.read_text(encoding="utf-8"))
                if "match_info" not in data:
                    dets = _get_detections(data)
                    mi = _compute_match_info(dets)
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
    import shutil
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
                        img_url = _build_image_url(rec.image_path)
                        matches.append({
                            "ocr_text": d["ocr_text"],
                            "similarity": round(sim, 4),
                            "source": rec.source or rec.id,
                            "image_url": img_url,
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
                    dets = _get_detections(data)
                    img_file = next(folder.glob("frame*.jpg"), None)
                    img_url = f"/outputs/{folder.name}/{img_file.name}" if img_file else None
                    for d in dets:
                        if d.get("class_name") == target_class and d.get("ocr_text"):
                            sim = SequenceMatcher(None, req.text, d["ocr_text"]).ratio()
                            if sim >= req.threshold:
                                matches.append({
                                    "ocr_text": d["ocr_text"],
                                    "similarity": round(sim, 4),
                                    "source": data.get("source", folder.name),
                                    "image_url": img_url,
                                })
                except:
                    pass

    return {"success": True, "matches": matches[:50], "match_count": len(matches[:50])}


@router.post("/stream/start", response_model=InspectionResponse)
def start_stream_endpoint(req: StreamStartRequest, db: Session = Depends(get_db)):
    stream_id = start_stream(req.source, req.interval)
    return InspectionResponse(
        success=True,
        data=InspectionResult(
            id=stream_id,
            timestamp=datetime.now(timezone.utc),
            source=req.source,
            stream_id=stream_id,
        ),
    )


@router.post("/stream/{stream_id}/stop", response_model=InspectionResponse)
def stop_stream_endpoint(stream_id: str):
    ok = stop_stream(stream_id)
    if not ok:
        raise HTTPException(404, "Stream not found")
    return InspectionResponse(success=True)


@router.get("/stream/{stream_id}/latest", response_model=InspectionResponse)
def get_latest_result(stream_id: str):
    stream = get_stream(stream_id)
    if not stream:
        raise HTTPException(404, "Stream not found")
    return InspectionResponse(
        success=True,
        data=stream.get("latest"),
    )


@router.get("/streams", response_model=StreamListResponse)
def list_active_streams():
    streams = list_streams()
    info_list = []
    for s in streams:
        info_list.append(StreamInfo(
            stream_id=s["stream_id"],
            source=s["source"],
            status=s["status"],
            started_at=s["started_at"],
            latest_result=s.get("latest"),
        ))
    return StreamListResponse(success=True, streams=info_list)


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
        dets = []
        if rec.detections_json:
            dets_raw = json.loads(rec.detections_json)
            dets = [DetectionResult(**d) for d in dets_raw]
        results.append(InspectionResult(
            id=rec.id,
            timestamp=rec.timestamp,
            source=rec.source,
            stream_id=rec.stream_id,
            image_url=f"/outputs/{rec.id}/frame.jpg" if rec.image_path else None,
            detections=dets,
            chasis_text=rec.chasis_text,
            label_text=rec.label_text,
            match_status=rec.match_status,
            confidence=rec.confidence,
            processing_time_ms=rec.processing_time_ms,
        ))
    return InspectionResponse(success=True, data=results)


@router.post("/session/save")
def save_session(req: SaveSessionRequest, db: Session = Depends(get_db)):
    try:
        session = ValidationSession(
            id=str(uuid.uuid4()),
            label_id=req.label_id,
            motor_id=req.motor_id,
            source=req.source,
            barcode_text=req.barcode_text,
            judged_text=req.judged_text,
            ocr_text=req.ocr_text,
            motor_text=req.motor_text,
            match_result=req.match_result,
            similarity=req.similarity,
            label_image_url=req.label_image_url,
            motor_image_url=req.motor_image_url,
        )
        db.add(session)
        db.commit()
        return {"success": True, "session_id": session.id}
    except Exception as e:
        log.warning(f"Save session failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/sessions/report", response_model=SessionReportResponse)
def get_sessions_report(db: Session = Depends(get_db)):
    try:
        records = (
            db.query(InspectionRecord)
            .order_by(InspectionRecord.timestamp.desc())
            .limit(50)
            .all()
        )
        sources = {}
        for r in records:
            raw = []
            if r.detections_json:
                raw = json.loads(r.detections_json)
            dets = _get_detections({"detections": raw}) if raw and isinstance(raw[0], dict) and "class_name" not in raw[0] else raw
            has_nmotor = any(d.get("class_name") == "nmotor" for d in dets if isinstance(d, dict))
            has_netiqueta = any(d.get("class_name") == "netiqueta" for d in dets if isinstance(d, dict))
            is_label = has_netiqueta or bool(r.barcode_text or r.label_text)
            is_motor = has_nmotor or bool(r.chasis_text)
            src = r.source or r.id
            if src not in sources:
                sources[src] = {"label": None, "motor": None}
            entry = {
                "id": r.id,
                "timestamp": r.timestamp,
                "source": r.source,
                "barcode_text": r.barcode_text,
                "judged_text": r.judged_text,
                "ocr_text": r.label_text or "",
                "motor_text": r.chasis_text or "",
                "match_result": r.match_status,
                "image_url": _build_image_url(r.image_path),
            }
            if is_label:
                if sources[src]["label"] is None or r.barcode_text:
                    sources[src]["label"] = entry
            elif is_motor:
                if sources[src]["motor"] is None:
                    sources[src]["motor"] = entry
            else:
                if sources[src]["label"] is None:
                    sources[src]["label"] = entry

        items = []
        for src, pair in sources.items():
            label = pair["label"]
            motor = pair["motor"]
            label_text = (label or {}).get("ocr_text", "")
            motor_text = (motor or {}).get("motor_text", "")
            match_result = None
            if label_text and motor_text:
                a = label_text.replace(" ", "").replace("\t", "")
                b = motor_text.replace(" ", "").replace("\t", "")
                if a and b:
                    max_len = max(len(a), len(b))
                    same = sum(1 for i in range(min(len(a), len(b))) if a[i] == b[i])
                    sim = same / max_len if max_len > 0 else 0
                    match_result = sim >= 0.85

            row_id = (label or motor)["id"]

            items.append(SessionReportItem(
                id=row_id,
                timestamp=(label or motor)["timestamp"],
                source=src,
                barcode_text=(label or {}).get("barcode_text"),
                judged_text=(label or {}).get("judged_text"),
                ocr_text=label_text,
                motor_text=motor_text,
                match_result=match_result if match_result is not None else (motor or {}).get("match_result"),
                label_image_url=(label or {}).get("image_url"),
                motor_image_url=(motor or {}).get("image_url"),
            ))

        # — casamiento: vincular registros relacionados via ValidationSession —
        try:
            sessions_db = db.query(ValidationSession).all()
            # label_id → linked motor_image_url
            link_label_to_motor = {}
            # motor_id → linked label_image_url
            link_motor_to_label = {}
            for vs in sessions_db:
                if vs.label_id and vs.motor_image_url:
                    link_label_to_motor[vs.label_id] = vs.motor_image_url
                if vs.motor_id and vs.label_image_url:
                    link_motor_to_label[vs.motor_id] = vs.label_image_url
            for item in items:
                if not item.motor_image_url and item.id in link_label_to_motor:
                    item.matched_motor_image_url = link_label_to_motor[item.id]
                if not item.label_image_url and item.id in link_motor_to_label:
                    item.matched_label_image_url = link_motor_to_label[item.id]
        except Exception as link_e:
            log.warning(f"Casamiento lookup failed: {link_e}")

        return SessionReportResponse(success=True, sessions=items)
    except Exception as e:
        log.warning(f"Sessions report query failed: {e}")
        return SessionReportResponse(success=False, sessions=[])


@router.post("/label/generate")
def generate_label(req: LabelPrintRequest):
    try:
        import io
        from reportlab.lib.units import mm
        from reportlab.pdfgen import canvas
        from reportlab.graphics.barcode import code128
        from reportlab.lib.utils import ImageReader
        import barcode
        from barcode.writer import ImageWriter
        from datetime import datetime

        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(100*mm, 70*mm))
        w, h = 100*mm, 70*mm

        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.setFont("Helvetica-Bold", 10)
        c.drawCentredString(w/2, h - 12*mm, "ETIQUETA DE MOTOR")

        c.setFont("Helvetica", 6)
        c.setFillColorRGB(0.5, 0.5, 0.5)
        c.drawCentredString(w/2, h - 17*mm, datetime.now().strftime("%d/%m/%Y %H:%M"))

        motor = req.motor_text.strip()
        bc_val = (req.barcode_text or motor).strip()

        c.setFont("Helvetica-Bold", 14)
        c.setFillColorRGB(0, 0, 0)
        c.drawCentredString(w/2, h - 28*mm, motor)

        try:
            code128_b = code128.Code128(bc_val, barHeight=12*mm, barWidth=0.3*mm)
            code128_b.drawOn(c, (w - code128_b.width) / 2, h - 48*mm)
        except Exception:
            rv = barcode.get_barcode_class("code128")
            rv_inst = rv(bc_val, writer=ImageWriter())
            bc_bytes = io.BytesIO()
            rv_inst.write(bc_bytes)
            bc_bytes.seek(0)
            c.drawImage(ImageReader(bc_bytes), (w - 80*mm) / 2, h - 50*mm, width=80*mm, height=14*mm)

        c.setFont("Courier", 5)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.drawCentredString(w/2, 4*mm, bc_val)

        c.showPage()
        c.save()
        pdf_bytes = buf.getvalue()
        buf.close()

        from fastapi.responses import Response
        return Response(content=pdf_bytes, media_type="application/pdf",
                        headers={"Content-Disposition": f"attachment; filename=etiqueta_{motor.replace(' ', '_').replace('/', '_')}.pdf"})
    except ImportError as ie:
        log.warning(f"generate_label import error: {ie}")
        return {"success": False, "error": "Faltan librerias: reportlab o python-barcode"}
    except Exception as e:
        log.warning(f"generate_label error: {e}")
        return {"success": False, "error": str(e)}
