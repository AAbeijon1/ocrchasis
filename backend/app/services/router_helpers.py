import os
import json
from difflib import SequenceMatcher
from pathlib import Path

import cv2

from app.config import OUTPUT_DIR, OCR_MIN_CONFIDENCE
from app.models import InspectionRecord
from app.schemas import DetectionResult, ProcessedFrame, BoundingBox

VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".flv", ".wmv"}
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp"}


def is_video(filename: str) -> bool:
    return Path(filename).suffix.lower() in VIDEO_EXTENSIONS


def build_image_url(image_path: str | None) -> str | None:
    if not image_path:
        return None
    rel = os.path.relpath(image_path, OUTPUT_DIR)
    return "/outputs/" + rel.replace("\\", "/")


def get_detections(data_item):
    dets = data_item.get("detections")
    if dets is None:
        dets = []
        for f in data_item.get("frames") or []:
            dets.extend(f.get("detections") or [])
    return dets


def compute_match_info(detections):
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


def draw_annotations(img, detections, barcode_text=None):
    for d in detections:
        b = d.bbox
        color = (0, 255, 65) if d.class_name == "nmotor" else (255, 128, 0)
        cv2.rectangle(img, (b.x1, b.y1), (b.x2, b.y2), color, 3)
        cv2.putText(img, f"{d.class_name} {b.confidence:.2f}", (b.x1, max(b.y1 - 8, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        if d.ocr_text:
            for li, line in enumerate(d.ocr_text.split("\n")):
                ty = b.y2 + 24 + li * 22
                cv2.putText(img, line, (b.x1, ty),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
    if barcode_text:
        cv2.putText(img, f"BARCODE: {barcode_text}", (10, 30),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 255), 2)
    return img


def save_record_to_db(db, record_id, source, out_dir, dets, chasis_text, confidence, elapsed):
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
        import logging
        logging.getLogger("motor-inspection").warning(f"DB save skipped: {e}")


def process_window(frame, bboxes, win_idx, out_dir) -> ProcessedFrame | None:
    nmotor_dets = [b for b in bboxes if b.label == "nmotor"]
    if not nmotor_dets:
        return None
    best = max(nmotor_dets, key=lambda b: b.confidence)
    b = best
    import logging
    log = logging.getLogger("motor-inspection")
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
