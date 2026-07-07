import sys
import argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cv2
import numpy as np
from PIL import Image
import io
from ultralytics import YOLO
from app.config import MODEL_PATH, DETECTION_CONFIDENCE


def _draw_boxes(img, results, ocr_map=None):
    out = img.copy()
    for box, cls_id, conf in zip(results[0].boxes.xyxy, results[0].boxes.cls, results[0].boxes.conf):
        x1, y1, x2, y2 = map(int, box.tolist())
        label = results[0].names[int(cls_id.item())]
        c = float(conf)
        color = (0, 255, 65) if label == "nmotor" else (255, 0, 64)
        cv2.rectangle(out, (x1, y1), (x2, y2), color, 3)
        cv2.putText(out, f"{label} {c:.2f}", (x1, max(y1 - 8, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2)
        if ocr_map and label in ocr_map:
            text = ocr_map[label]
            for li, line in enumerate(text.split("\n")):
                ty = y2 + 24 + li * 22
                cv2.putText(out, line, (x1, ty),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)
    return out


def process_image(path: str, conf: float, do_ocr: bool):
    model = YOLO(str(Path(MODEL_PATH).resolve()))
    img = cv2.imread(path)
    if img is None:
        print(f"ERROR: no se pudo leer '{path}'")
        return

    print(f"Imagen: {img.shape}")
    results = model(img, conf=conf, verbose=False)

    if results[0].boxes is None or len(results[0].boxes) == 0:
        print("No se detectó ningún objeto")
        return

    print(f"Detectado: {len(results[0].boxes)} objetos")
    ocr_map = {}
    for box, cls_id, conf in zip(results[0].boxes.xyxy, results[0].boxes.cls, results[0].boxes.conf):
        x1, y1, x2, y2 = map(int, box.tolist())
        label = results[0].names[int(cls_id.item())]
        print(f"  {label}: conf={float(conf):.3f} box=({x1},{y1},{x2},{y2})")

        if do_ocr and label == "nmotor":
            from app.services.openrouter_ocr import extract_text
            crop = img[y1:y2, x1:x2]
            crop_rgb = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
            pil_img = Image.fromarray(crop_rgb)
            buf = io.BytesIO()
            pil_img.save(buf, format="JPEG", quality=95)
            text = extract_text(buf.getvalue())
            print(f"  OCR: '{text}'")
            ocr_map[label] = text

    out = _draw_boxes(img, results, ocr_map)
    out_path = "test_output.jpg"
    cv2.imwrite(out_path, out)
    print(f"\nArchivo guardado: {out_path}")


def process_video(path: str, conf: float):
    model = YOLO(str(Path(MODEL_PATH).resolve()))
    cap = cv2.VideoCapture(path)
    fps = cap.get(cv2.CAP_PROP_FPS)
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    window_size = max(1, int(fps * 3))

    out_dir = Path("outputs_test")
    out_dir.mkdir(exist_ok=True)

    windows = {}
    for i in range(total):
        ret, frame = cap.read()
        if not ret:
            break
        results = model(frame, conf=conf, verbose=False)
        if results[0].boxes is not None:
            for box, cls_id, conf_val in zip(results[0].boxes.xyxy, results[0].boxes.cls, results[0].boxes.conf):
                label = results[0].names[int(cls_id.item())]
                if label == "nmotor":
                    win_idx = i // window_size
                    windows.setdefault(win_idx, []).append((i, frame, float(conf_val), box))

    cap.release()

    saved = 0
    for win_idx in sorted(windows.keys()):
        entries = windows[win_idx]
        best = max(entries, key=lambda e: e[2])
        i, frame, conf_val, box = best
        x1, y1, x2, y2 = map(int, box.tolist())
        img = frame.copy()
        cv2.rectangle(img, (x1, y1), (x2, y2), (0, 255, 65), 3)
        cv2.putText(img, f"nmotor {conf_val:.2f}", (x1, max(y1 - 8, 20)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 65), 2)
        fname = f"frame_{win_idx:04d}.jpg"
        cv2.imwrite(str(out_dir / fname), img)
        saved += 1
        print(f"Window {win_idx}: frame {entries[0][0]}-{entries[-1][0]}, best conf={conf_val:.2f}")

    print(f"\n{saved} frames guardados en {out_dir}/")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Test de detección YOLO")
    parser.add_argument("source", help="Ruta a imagen o video")
    parser.add_argument("--conf", type=float, default=DETECTION_CONFIDENCE,
                        help=f"Confianza mínima (default: {DETECTION_CONFIDENCE})")
    parser.add_argument("--ocr", action="store_true", help="Ejecutar OCR (solo imagen)")
    args = parser.parse_args()

    ext = Path(args.source).suffix.lower()
    video_exts = {".mp4", ".avi", ".mov", ".mkv", ".webm", ".flv", ".wmv"}

    if ext in video_exts:
        process_video(args.source, args.conf)
    else:
        process_image(args.source, args.conf, args.ocr)
