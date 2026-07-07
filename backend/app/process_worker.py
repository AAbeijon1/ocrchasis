import sys
import os
import json
import argparse
import traceback
import time
from difflib import SequenceMatcher
from pathlib import Path

# Ultralytics imprime warnings a stdout — redirigimos a stderr
_ORIG_STDOUT = sys.stdout
sys.stdout = sys.stderr

os.environ.setdefault("YOLO_CONFIG_DIR", "/tmp/ultralytics")

import cv2
import numpy as np
from ultralytics import YOLO
from PIL import Image
import io

_OUT_DIR = None


def log(msg):
    print(f"[pw] [{time.strftime('%H:%M:%S')}] {msg}", file=sys.stderr, flush=True)


def _emit(data: dict):
    _ORIG_STDOUT.write(json.dumps(data) + "\n")
    _ORIG_STDOUT.flush()


def _fatal_and_exit(err: str):
    log(err)
    log(traceback.format_exc())
    _emit({"error": err, "frames": [], "total_frames": 0, "frames_saved": 0})
    sys.exit(0)


log("Starting")
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
log(f"sys.path={sys.path[0]}, cwd={os.getcwd()}")

try:
    from app.config import MODEL_PATH, DETECTION_CONFIDENCE, OCR_MIN_CONFIDENCE
    log(f"Config: path={MODEL_PATH}, conf={DETECTION_CONFIDENCE}, ocr_min={OCR_MIN_CONFIDENCE}")
except Exception as e:
    _fatal_and_exit(f"Config import error: {e}")

try:
    MODEL = YOLO(str(Path(MODEL_PATH).resolve()))
    log(f"Model loaded, classes: {MODEL.names}")
except Exception as e:
    _fatal_and_exit(f"Model load error: {e}")

CONF = DETECTION_CONFIDENCE
IMAGE_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp", ".tiff", ".webp"}
VIDEO_EXTENSIONS = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".flv", ".wmv"}


def _iou(a, b):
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
            if all(_iou(b, a) < iou_thresh for a in alive):
                alive.append(b)
        kept.extend(alive)
    return kept


def _is_video(filename: str) -> bool:
    return Path(filename).suffix.lower() in VIDEO_EXTENSIONS


def detect(image: np.ndarray) -> list[dict]:
    results = MODEL(image, conf=CONF, verbose=False)
    bboxes = []
    if results and results[0].boxes is not None:
        r = results[0]
        for box, cls_id, conf in zip(r.boxes.xyxy, r.boxes.cls, r.boxes.conf):
            x1, y1, x2, y2 = map(int, box.tolist())
            label = MODEL.names[int(cls_id.item())]
            c = round(float(conf), 4)
            bboxes.append({
                "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                "label": label,
                "confidence": c,
            })
    bboxes = nms(bboxes, iou_thresh=0.5)
    filtered = []
    for b in bboxes:
        bw = b["x2"] - b["x1"]
        bh = b["y2"] - b["y1"]
        if b["label"] == "nmotor":
            area = bw * bh
            if bw < 40 or bh < 40:
                log(f"  SKIP {b['label']} conf={b['confidence']:.4f} too small ({bw}x{bh})")
                continue
            if area < 5000:
                log(f"  SKIP {b['label']} conf={b['confidence']:.4f} area too small ({area})")
                continue
            ratio = max(bw, bh) / max(1, min(bw, bh))
            if ratio > 5:
                log(f"  SKIP {b['label']} conf={b['confidence']:.4f} bad aspect ratio ({ratio:.1f})")
                continue
        elif b["label"] == "netiqueta":
            if bw < 20 or bh < 20:
                log(f"  SKIP {b['label']} conf={b['confidence']:.4f} too small ({bw}x{bh})")
                continue
            crop = image[b["y1"]:b["y2"], b["x1"]:b["x2"]]
            if crop.size > 0:
                gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
                avg = gray.mean()
                if avg < 80:
                    log(f"  SKIP {b['label']} conf={b['confidence']:.4f} too dark (avg={avg:.0f})")
                    continue
        filtered.append(b)
    nmotor_count = sum(1 for b in filtered if b["label"] == "nmotor")
    net_count = sum(1 for b in filtered if b["label"] == "netiqueta")
    skipped = len(bboxes) - len(filtered)
    log(f"detect: {len(bboxes)} raw -> {len(filtered)} (nmotor={nmotor_count}, netiqueta={net_count}, skipped={skipped})")
    return filtered


def _inspect(frame, b):
    from app.services.openrouter_ocr import inspect_bbox
    result = inspect_bbox(frame, b)
    log(f"inspect: is_motor={result['is_motor']} number='{result['motor_number']}' raw='{result['raw']}'")
    return result


NMOTOR_COLOR = (0, 255, 65)
NETIQUETA_COLOR = (255, 128, 0)


def _draw_detections(frame, detections):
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


def process_image(path: str, out_dir: Path):
    t0 = time.perf_counter()
    log(f"process_image: {path}")
    frame = cv2.imread(path)
    if frame is None:
        log("cv2.imread FAILED")
        return {"error": "Could not decode image", "frames": [], "total_frames": 0, "frames_saved": 0}

    log(f"frame shape: {frame.shape}")
    bboxes = detect(frame)
    nmotor = [b for b in bboxes if b["label"] == "nmotor"]
    netiqueta = [b for b in bboxes if b["label"] == "netiqueta"]
    log(f"candidates: nmotor={len(nmotor)}, netiqueta={len(netiqueta)}")

    if not nmotor and not netiqueta:
        elapsed = round((time.perf_counter() - t0) * 1000, 1)
        log(f"No detections. Total: {elapsed}ms")
        return {"frames": [], "total_frames": 1, "frames_saved": 0}

    detections = []
    nmotor_text = ""
    label_text = ""

    if nmotor:
        best = max(nmotor, key=lambda b: b["confidence"])
        log(f"Best nmotor: conf={best['confidence']:.4f}")
        do_ocr = best["confidence"] >= OCR_MIN_CONFIDENCE
        if do_ocr:
            log("nmotor Inspect: YES")
            result = _inspect(frame, best)
            is_motor = result["is_motor"]
            nmotor_text = result["motor_number"] if is_motor else ""
            log(f"nmotor result: is_motor={is_motor}, ocr='{nmotor_text}'")
        else:
            log("nmotor Inspect: SKIPPED")
            is_motor = False
            nmotor_text = ""
        detections.append({
            "class_name": "nmotor",
            "bbox": best,
            "ocr_text": nmotor_text,
            "is_motor": is_motor,
        })

    if netiqueta:
        best_net = max(netiqueta, key=lambda b: b["confidence"])
        log(f"Best netiqueta: conf={best_net['confidence']:.4f}")
        from app.services.openrouter_ocr import read_label_text
        label_text = read_label_text(frame, best_net)
        log(f"netiqueta ocr='{label_text}'")
        detections.append({
            "class_name": "netiqueta",
            "bbox": best_net,
            "ocr_text": label_text,
            "is_label": True,
        })

    match_info = None
    if nmotor_text and label_text:
        _a = nmotor_text.replace(" ", "").replace("\t", "")
        _b = label_text.replace(" ", "").replace("\t", "")
        _sim = SequenceMatcher(None, _a, _b).ratio()
        match_info = {"match": _sim >= 0.85, "similarity": round(_sim, 4)}

    elapsed = round((time.perf_counter() - t0) * 1000, 1)

    has_any_text = any(d.get("ocr_text") for d in detections)
    if not has_any_text:
        log(f"No OCR text from any detection. Total: {elapsed}ms")
        return {"frames": [], "total_frames": 1, "frames_saved": 0}

    combined_text = " | ".join(
        f"{d['class_name']}: {d['ocr_text']}" for d in detections if d.get("ocr_text")
    )
    img_out = _draw_detections(frame, detections)
    fname = "frame_0000.jpg"
    cv2.imwrite(str(out_dir / fname), img_out)
    txt_path = out_dir / "opencv.txt"
    with open(txt_path, "a", encoding="utf-8") as f:
        f.write("--- Window 0 ---\n" + combined_text + "\n\n")

    log(f"Done: {elapsed}ms, detections={len(detections)}")

    return {
        "frames": [{
            "frame_number": 0,
            "image_url": "/outputs/" + out_dir.name + "/" + fname,
            "detections": detections,
            "ocr_text": combined_text,
            "match_info": match_info,
        }],
        "total_frames": 1,
        "frames_saved": 1,
    }


def process_video(path: str, out_dir: Path):
    t0 = time.perf_counter()
    log(f"process_video: {path}")
    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        log("VideoCapture FAILED")
        return {"error": "Could not open video", "frames": [], "total_frames": 0, "frames_saved": 0}

    fps = cap.get(cv2.CAP_PROP_FPS)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    log(f"video: fps={fps}, total_frames={total}")

    window_size = max(1, int(fps * 3))
    frame_interval = max(1, int(fps))
    frames = []
    v_idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if v_idx % frame_interval != 0:
            v_idx += 1
            continue
        frames.append((v_idx, frame))
        v_idx += 1
    cap.release()
    log(f"Sampled {len(frames)} frames (1 per {frame_interval} frames)")

    windows = {}
    total_frames = len(frames)

    for idx, (frame_idx, frame) in enumerate(frames):
        win_idx = frame_idx // window_size
        bboxes = detect(frame)
        nmotor = [b for b in bboxes if b["label"] == "nmotor"]
        net = [b for b in bboxes if b["label"] == "netiqueta"]
        entry = {"frame_idx": frame_idx, "frame": frame}
        if nmotor:
            entry["nmotor"] = max(nmotor, key=lambda b: b["confidence"])
        if net:
            entry["netiqueta"] = max(net, key=lambda b: b["confidence"])
        if nmotor or net:
            windows.setdefault(win_idx, []).append(entry)

    log(f"Windows with detections: {len(windows)}/{max(1, total_frames // window_size)}")

    out_frames = []
    for w in sorted(windows.keys()):
        entries = windows[w]
        if not entries:
            continue

        best_entry = max(entries, key=lambda e: max(
            (e.get("nmotor") or {"confidence": 0})["confidence"],
            (e.get("netiqueta") or {"confidence": 0})["confidence"],
        ))
        best_frame = best_entry["frame"]
        detections = []

        b_nmotor = best_entry.get("nmotor")
        b_net = best_entry.get("netiqueta")

        if b_nmotor:
            log(f"Window {w}: nmotor conf={b_nmotor['confidence']:.4f}")
            do_ocr = b_nmotor["confidence"] >= OCR_MIN_CONFIDENCE
            if do_ocr:
                result = _inspect(best_frame, b_nmotor)
                is_motor = result["is_motor"]
                nmotor_text = result["motor_number"] if is_motor else ""
            else:
                is_motor = False
                nmotor_text = ""
            detections.append({
                "class_name": "nmotor",
                "bbox": b_nmotor,
                "ocr_text": nmotor_text,
                "is_motor": is_motor,
            })

        if b_net:
            log(f"Window {w}: netiqueta conf={b_net['confidence']:.4f}")
            from app.services.openrouter_ocr import read_label_text
            label_text = read_label_text(best_frame, b_net)
            log(f"  netiqueta ocr='{label_text}'")
            detections.append({
                "class_name": "netiqueta",
                "bbox": b_net,
                "ocr_text": label_text,
                "is_label": True,
            })

        match_info = None
        nmotor_ocr = None
        net_ocr = None
        for d in detections:
            if d.get("class_name") == "nmotor" and d.get("ocr_text"):
                nmotor_ocr = d["ocr_text"]
            if d.get("class_name") == "netiqueta" and d.get("ocr_text"):
                net_ocr = d["ocr_text"]
        if nmotor_ocr and net_ocr:
            _a = nmotor_ocr.replace(" ", "").replace("\t", "")
            _b = net_ocr.replace(" ", "").replace("\t", "")
            _sim = SequenceMatcher(None, _a, _b).ratio()
            match_info = {"match": _sim >= 0.85, "similarity": round(_sim, 4)}

        has_any_text = any(d.get("ocr_text") for d in detections)
        if not has_any_text:
            log(f"  Window {w}: no OCR text, skipping")
            continue

        combined_text = " | ".join(
            f"{d['class_name']}: {d['ocr_text']}" for d in detections if d.get("ocr_text")
        )
        img_out = _draw_detections(best_frame, detections)
        fname = "frame_" + f"{w:04d}" + ".jpg"
        cv2.imwrite(str(out_dir / fname), img_out)
        txt_path = out_dir / "opencv.txt"
        with open(txt_path, "a", encoding="utf-8") as f:
            f.write("--- Window " + str(w) + " ---\n" + combined_text + "\n\n")

        out_frames.append({
            "frame_number": w,
            "image_url": "/outputs/" + out_dir.name + "/" + fname,
            "detections": detections,
            "ocr_text": combined_text,
            "match_info": match_info,
        })

    elapsed = round((time.perf_counter() - t0) * 1000, 1)
    log(f"Done: {elapsed}ms, frames_saved={len(out_frames)}")

    return {
        "frames": out_frames,
        "total_frames": total_frames,
        "frames_saved": len(out_frames),
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--video_path", required=True)
    parser.add_argument("--out_dir", required=True)
    parser.add_argument("--filename", required=True)
    parser.add_argument("--is_image", required=True)
    args = parser.parse_args()

    _OUT_DIR = args.out_dir
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    is_image = args.is_image.lower() == "true"

    try:
        if is_image:
            result = process_image(args.video_path, out_dir)
        else:
            result = process_video(args.video_path, out_dir)
    except Exception as e:
        log(f"Error: {e}")
        log(traceback.format_exc())
        result = {"error": str(e), "frames": [], "total_frames": 0, "frames_saved": 0}

    _emit(result)
