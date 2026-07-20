import sys
import time
from difflib import SequenceMatcher
from pathlib import Path

import cv2

IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".flv", ".wmv"}
NMOTOR_COLOR = (0, 255, 65)
NETIQUETA_COLOR = (255, 128, 0)


def log(msg):
    print(f"[pw] [{time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def iou(a, b):
    ix1 = max(a["x1"], b["x1"])
    iy1 = max(a["y1"], b["y1"])
    ix2 = min(a["x2"], b["x2"])
    iy2 = min(a["y2"], b["y2"])
    inter = max(0, ix2 - ix1) * max(0, iy2 - iy1)
    area_a = (a["x2"] - a["x1"]) * (a["y2"] - a["y1"])
    area_b = (b["x2"] - b["x1"]) * (b["y2"] - b["y1"])
    union = area_a + area_b - inter
    return inter / union if union > 0 else 0


def nms(bboxes, iou_thresh=0.5):
    if not bboxes:
        return []
    by_class = {}
    for b in bboxes:
        by_class.setdefault(b["label"], []).append(b)
    kept = []
    for label, boxes in by_class.items():
        boxes.sort(key=lambda b: b["confidence"], reverse=True)
        alive = []
        for b in boxes:
            if all(iou(b, a) < iou_thresh for a in alive):
                alive.append(b)
        kept.extend(alive)
    return kept


def is_video(filename: str) -> bool:
    return Path(filename).suffix.lower() in VIDEO_EXTENSIONS


def inspect_bbox(frame, b):
    from app.services.openrouter_ocr import inspect_bbox as _ib
    result = _ib(frame, b)
    log(f"inspect: is_motor={result['is_motor']} number='{result['motor_number']}' raw='{result['raw']}'")
    return result


def read_label(frame, b):
    from app.services.openrouter_ocr import read_label_text
    text = read_label_text(frame, b)
    log(f"netiqueta ocr='{text}'")
    return text


def draw_detections(frame, detections):
    img = frame.copy()
    y_offset = 0
    for d in detections:
        b = d["bbox"]
        color = NMOTOR_COLOR if d["class_name"] == "nmotor" else NETIQUETA_COLOR
        cv2.rectangle(img, (b["x1"], b["y1"]), (b["x2"], b["y2"]), color, 3)
        lbl = f"{d['class_name']} {b['confidence']:.2f}"
        cv2.putText(img, lbl, (b["x1"], max(b["y1"] - 8, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        ocr = d.get("ocr_text", "")
        if ocr:
            for li, line in enumerate(ocr.split("\n")):
                ty = b["y2"] + 24 + li * 22 + y_offset
                cv2.putText(img, line, (b["x1"], ty),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
            y_offset += len(ocr.split("\n")) * 22 + 4
    return img


def compute_match(nmotor_text: str, label_text: str):
    if not nmotor_text or not label_text:
        return None
    a = nmotor_text.replace(" ", "").replace("\t", "")
    b = label_text.replace(" ", "").replace("\t", "")
    sim = SequenceMatcher(None, a, b).ratio()
    return {"match": sim >= 0.85, "similarity": round(sim, 4)}


def match_from_detections(detections: list):
    nmotor_ocr = next((d["ocr_text"] for d in detections if d.get("class_name") == "nmotor" and d.get("ocr_text")), None)
    net_ocr = next((d["ocr_text"] for d in detections if d.get("class_name") == "netiqueta" and d.get("ocr_text")), None)
    return compute_match(nmotor_ocr, net_ocr)


def format_combined_text(detections: list):
    return " | ".join(
        f"{d['class_name']}: {d['ocr_text']}" for d in detections if d.get("ocr_text")
    )


def save_output(out_dir, fname, frame, detections, label):
    img_out = draw_detections(frame, detections)
    cv2.imwrite(str(out_dir / fname), img_out)
    txt_path = out_dir / "opencv.txt"
    with open(txt_path, "a", encoding="utf-8") as f:
        f.write(f"--- {label} ---\n{format_combined_text(detections)}\n\n")
