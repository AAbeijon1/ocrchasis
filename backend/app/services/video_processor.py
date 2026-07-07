import uuid
import time
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

import cv2
import numpy as np
from PIL import Image
import io

from app.config import OUTPUT_DIR, STREAM_FRAME_INTERVAL
from app.schemas import BoundingBox, DetectionResult, InspectionResult
from app.services.yolo_detector import detect
from app.services.openrouter_ocr import extract_text


_active_streams: dict[str, dict] = {}
_lock = threading.Lock()


def _save_result(record_id: str, frame: np.ndarray, bboxes: list[BoundingBox],
                 ocr_map: dict[str, str], elapsed: float, source: str, stream_id: str) -> InspectionResult:
    ts = datetime.now(timezone.utc)
    ts_str = ts.strftime("%Y%m%d_%H%M%S_%f")[:-3]
    out_dir = Path(OUTPUT_DIR) / f"{ts_str}_{record_id}"
    out_dir.mkdir(parents=True, exist_ok=True)

    img = frame.copy()
    for b in bboxes:
        color = (0, 255, 65) if b.label == "nmotor" else (255, 0, 64)
        cv2.rectangle(img, (b.x1, b.y1), (b.x2, b.y2), color, 3)
        cv2.putText(img, f"{b.label} {b.confidence:.2f}", (b.x1, max(b.y1 - 8, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)

    image_path = out_dir / "frame.jpg"
    cv2.imwrite(str(image_path), img)

    detections = []
    for b in bboxes:
        detections.append(DetectionResult(
            class_name=b.label,
            bbox=b,
            ocr_text=ocr_map.get(b.label, ""),
        ))

    nmotor_text = ocr_map.get("nmotor", "")
    netiqueta_text = ocr_map.get("netiqueta", "")
    match = None
    if nmotor_text and netiqueta_text:
        match = nmotor_text.strip() == netiqueta_text.strip()

    result_data = {
        "id": record_id,
        "timestamp": ts.isoformat(),
        "source": source,
        "stream_id": stream_id,
        "match_status": match,
        "processing_time_ms": round(elapsed, 1),
        "detections": [d.model_dump() for d in detections],
    }

    json_path = out_dir / "result.json"
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(result_data, f, indent=2, ensure_ascii=False)

    return InspectionResult(
        id=record_id,
        timestamp=ts,
        source=source,
        stream_id=stream_id,
        image_url=f"/outputs/{out_dir.name}/frame.jpg",
        json_url=f"/outputs/{out_dir.name}/result.json",
        detections=detections,
        chasis_text=nmotor_text,
        label_text=netiqueta_text,
        match_status=match,
        processing_time_ms=round(elapsed, 1),
    )


def _process_frame(frame: np.ndarray, source: str, stream_id: str) -> InspectionResult:
    record_id = str(uuid.uuid4())
    start = time.perf_counter()
    bboxes = detect(frame)
    ocr_map: dict[str, str] = {}
    if bboxes:
        pil_img = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        for b in bboxes:
            crop = pil_img.crop((b.x1, b.y1, b.x2, b.y2))
            buf = io.BytesIO()
            crop.save(buf, format="JPEG", quality=95)
            text = extract_text(buf.getvalue())
            ocr_map[b.label] = text
    elapsed = (time.perf_counter() - start) * 1000
    return _save_result(record_id, frame, bboxes, ocr_map, elapsed, source, stream_id)


def _stream_worker(stream_id: str, source: str, interval: float):
    cap = cv2.VideoCapture(source)
    if not cap.isOpened():
        with _lock:
            if stream_id in _active_streams:
                _active_streams[stream_id]["status"] = "error"
        return

    with _lock:
        if stream_id in _active_streams:
            _active_streams[stream_id]["status"] = "running"

    while True:
        with _lock:
            if stream_id not in _active_streams or _active_streams[stream_id]["status"] == "stopping":
                break

        ret, frame = cap.read()
        if not ret:
            time.sleep(interval)
            continue

        result = _process_frame(frame, source, stream_id)
        with _lock:
            if stream_id in _active_streams:
                _active_streams[stream_id]["latest"] = result

        time.sleep(interval)

    cap.release()
    with _lock:
        if stream_id in _active_streams:
            _active_streams[stream_id]["status"] = "stopped"


def start_stream(source: str, interval: float | None = None) -> str:
    stream_id = str(uuid.uuid4())[:8]
    interval = interval or STREAM_FRAME_INTERVAL
    stream_info = {
        "stream_id": stream_id,
        "source": source,
        "status": "starting",
        "started_at": datetime.now(timezone.utc),
        "latest": None,
    }
    with _lock:
        _active_streams[stream_id] = stream_info
    thread = threading.Thread(target=_stream_worker, args=(stream_id, source, interval), daemon=True)
    thread.start()
    return stream_id


def stop_stream(stream_id: str) -> bool:
    with _lock:
        if stream_id not in _active_streams:
            return False
        _active_streams[stream_id]["status"] = "stopping"
    return True


def get_stream(stream_id: str) -> dict | None:
    with _lock:
        return _active_streams.get(stream_id)


def list_streams() -> list[dict]:
    with _lock:
        return list(_active_streams.values())
