import sys, os, json, argparse, traceback, time
from pathlib import Path
# Ensure backend/ is on sys.path when run as a subprocess
_worker_root = str(Path(__file__).resolve().parent.parent)
if _worker_root not in sys.path:
    sys.path.insert(0, _worker_root)
_ORIG_STDOUT = sys.stdout
sys.stdout = sys.stderr
os.environ.setdefault("YOLO_CONFIG_DIR", "/tmp/ultralytics")
import cv2
import numpy as np
from ultralytics import YOLO
from app.services import worker_helpers as wh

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
try:
    from app.config import MODEL_PATH, DETECTION_CONFIDENCE, OCR_MIN_CONFIDENCE
except Exception as e:
    _fatal_and_exit(f"Config import error: {e}")
try:
    MODEL = YOLO(str(Path(MODEL_PATH).resolve()))
    log(f"Model loaded, classes: {MODEL.names}")
except Exception as e:
    _fatal_and_exit(f"Model load error: {e}")
CONF = DETECTION_CONFIDENCE


def detect(image: np.ndarray) -> list[dict]:
    results = MODEL(image, conf=CONF, verbose=False)
    bboxes = []
    if results and results[0].boxes is not None:
        r = results[0]
        for box, cls_id, conf in zip(r.boxes.xyxy, r.boxes.cls, r.boxes.conf):
            x1, y1, x2, y2 = map(int, box.tolist())
            bboxes.append({
                "x1": x1, "y1": y1, "x2": x2, "y2": y2,
                "label": MODEL.names[int(cls_id.item())],
                "confidence": round(float(conf), 4),
            })
    bboxes = wh.nms(bboxes, iou_thresh=0.5)
    filtered = []
    for b in bboxes:
        bw = b["x2"] - b["x1"]; bh = b["y2"] - b["y1"]
        if b["label"] == "nmotor":
            if bw < 40 or bh < 40 or (bw * bh) < 5000 or max(bw, bh) / max(1, min(bw, bh)) > 5:
                log(f"  SKIP nmotor conf={b['confidence']:.4f} ({bw}x{bh})"); continue
        elif b["label"] == "netiqueta":
            if bw < 20 or bh < 20:
                log(f"  SKIP netiqueta conf={b['confidence']:.4f} too small ({bw}x{bh})"); continue
            crop = image[b["y1"]:b["y2"], b["x1"]:b["x2"]]
            if crop.size > 0 and cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY).mean() < 80:
                log(f"  SKIP netiqueta conf={b['confidence']:.4f} too dark"); continue
        filtered.append(b)
    log(f"detect: {len(bboxes)} raw -> {len(filtered)} (nmotor={sum(1 for b in filtered if b['label']=='nmotor')}, netiqueta={sum(1 for b in filtered if b['label']=='netiqueta')})")
    return filtered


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
        return {"frames": [], "total_frames": 1, "frames_saved": 0}

    detections = []; nmotor_text = ""; label_text = ""
    if nmotor:
        best = max(nmotor, key=lambda b: b["confidence"])
        log(f"Best nmotor: conf={best['confidence']:.4f}")
        if best["confidence"] >= OCR_MIN_CONFIDENCE:
            result = wh.inspect_bbox(frame, best)
            is_motor = result["is_motor"]
            nmotor_text = result["motor_number"] if is_motor else ""
        else:
            is_motor = False; nmotor_text = ""
        detections.append({"class_name": "nmotor", "bbox": best, "ocr_text": nmotor_text, "is_motor": is_motor})
    if netiqueta:
        best_net = max(netiqueta, key=lambda b: b["confidence"])
        log(f"Best netiqueta: conf={best_net['confidence']:.4f}")
        label_text = wh.read_label(frame, best_net)
        detections.append({"class_name": "netiqueta", "bbox": best_net, "ocr_text": label_text, "is_label": True})

    match_info = wh.compute_match(nmotor_text, label_text)
    has_any_text = any(d.get("ocr_text") for d in detections)
    if not has_any_text:
        return {"frames": [], "total_frames": 1, "frames_saved": 0}

    fname = "frame_0000.jpg"
    wh.save_output(out_dir, fname, frame, detections, "Window 0")
    log(f"Done: {(time.perf_counter() - t0) * 1000:.1f}ms, detections={len(detections)}")
    return {
        "frames": [{"frame_number": 0, "image_url": "/outputs/" + out_dir.name + "/" + fname,
            "detections": detections, "ocr_text": wh.format_combined_text(detections), "match_info": match_info}],
        "total_frames": 1, "frames_saved": 1,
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
    frames = []; v_idx = 0
    while True:
        ret, frame = cap.read()
        if not ret: break
        if v_idx % frame_interval == 0: frames.append((v_idx, frame))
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
        if nmotor: entry["nmotor"] = max(nmotor, key=lambda b: b["confidence"])
        if net: entry["netiqueta"] = max(net, key=lambda b: b["confidence"])
        if nmotor or net: windows.setdefault(win_idx, []).append(entry)
    log(f"Windows with detections: {len(windows)}/{max(1, total_frames // window_size)}")
    out_frames = []
    for w in sorted(windows.keys()):
        entries = windows[w]
        if not entries: continue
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
            if b_nmotor["confidence"] >= OCR_MIN_CONFIDENCE:
                result = wh.inspect_bbox(best_frame, b_nmotor)
                is_motor = result["is_motor"]
                nmotor_text = result["motor_number"] if is_motor else ""
            else:
                is_motor = False; nmotor_text = ""
            detections.append({"class_name": "nmotor", "bbox": b_nmotor, "ocr_text": nmotor_text, "is_motor": is_motor})
        if b_net:
            log(f"Window {w}: netiqueta conf={b_net['confidence']:.4f}")
            label_text = wh.read_label(best_frame, b_net)
            detections.append({"class_name": "netiqueta", "bbox": b_net, "ocr_text": label_text, "is_label": True})
        match_info = wh.match_from_detections(detections)
        if not any(d.get("ocr_text") for d in detections):
            log(f"  Window {w}: no OCR text, skipping"); continue
        fname = f"frame_{w:04d}.jpg"
        wh.save_output(out_dir, fname, best_frame, detections, f"Window {w}")
        out_frames.append({
            "frame_number": w, "image_url": "/outputs/" + out_dir.name + "/" + fname,
            "detections": detections, "ocr_text": wh.format_combined_text(detections), "match_info": match_info,
        })
    elapsed = round((time.perf_counter() - t0) * 1000, 1)
    log(f"Done: {elapsed}ms, frames_saved={len(out_frames)}")
    return {"frames": out_frames, "total_frames": total_frames, "frames_saved": len(out_frames)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--video_path", required=True)
    parser.add_argument("--out_dir", required=True)
    parser.add_argument("--filename", required=True)
    parser.add_argument("--is_image", required=True)
    args = parser.parse_args()
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    is_image = args.is_image.lower() == "true"
    try:
        result = process_image(args.video_path, out_dir) if is_image else process_video(args.video_path, out_dir)
    except Exception as e:
        log(f"Error: {e}")
        log(traceback.format_exc())
        result = {"error": str(e), "frames": [], "total_frames": 0, "frames_saved": 0}
    _emit(result)
