import sys, os, shutil, argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
os.environ.setdefault("YOLO_CONFIG_DIR", "/tmp/ultralytics")

import cv2
import numpy as np
from ultralytics import YOLO

_ORIG_STDOUT = sys.stdout
sys.stdout = sys.stderr

from app.config import MODEL_PATH, DETECTION_CONFIDENCE

def main():
    parser = argparse.ArgumentParser(description="Clasificar imágenes en motores/etiquetas")
    parser.add_argument("src", nargs="?", default=r"C:\Users\usuario\Downloads\filtro",
                        help="Carpeta con imágenes")
    parser.add_argument("--auto", action="store_true",
                        help="Modo automático (usa YOLO sin intervención)")
    args = parser.parse_args()

    src = Path(args.src)
    if not src.is_dir():
        print(f"ERROR: {src} no es una carpeta", file=sys.stderr)
        sys.exit(1)

    motores_dir = src / "motores"
    etiquetas_dir = src / "etiquetas"
    no_detect_dir = src / "sin_deteccion"
    motores_dir.mkdir(exist_ok=True)
    etiquetas_dir.mkdir(exist_ok=True)
    no_detect_dir.mkdir(exist_ok=True)

    exts = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp"}
    images = sorted([f for f in src.iterdir() if f.suffix.lower() in exts and f.is_file()])
    print(f"Archivos: {len(images)} ({'AUTO' if args.auto else 'MANUAL'})", file=sys.stderr)

    if args.auto:
        print("Cargando modelo YOLO...", file=sys.stderr)
        model = YOLO(str(Path(MODEL_PATH).resolve()))
        print(f"Modelo listo, conf={DETECTION_CONFIDENCE}", file=sys.stderr)

    stats = {"motores": 0, "etiquetas": 0, "sin_deteccion": 0, "omitido": 0}

    for img_path in images:
        if args.auto:
            frame = cv2.imread(str(img_path))
            if frame is None:
                print(f"  [SKIP] {img_path.name} (no se pudo leer)", file=sys.stderr)
                stats["omitido"] += 1
                continue
            results = model(frame, conf=DETECTION_CONFIDENCE, verbose=False)
            bboxes = []
            if results and results[0].boxes is not None:
                r = results[0]
                for box, cls_id, conf in zip(r.boxes.xyxy, r.boxes.cls, r.boxes.conf):
                    x1, y1, x2, y2 = map(int, box.tolist())
                    label = model.names[int(cls_id.item())]
                    bboxes.append({"label": label, "conf": float(conf), "x1": x1, "y1": y1, "x2": x2, "y2": y2})

            has_nmotor = any(b["label"] == "nmotor" for b in bboxes)
            has_netiqueta = any(b["label"] == "netiqueta" for b in bboxes)

            if has_nmotor and not has_netiqueta:
                dst = motores_dir / img_path.name
                shutil.copy2(str(img_path), str(dst))
                print(f"  [MOTOR]    {img_path.name}", file=sys.stderr)
                stats["motores"] += 1
            elif has_netiqueta and not has_nmotor:
                dst = etiquetas_dir / img_path.name
                shutil.copy2(str(img_path), str(dst))
                print(f"  [ETIQUETA] {img_path.name}", file=sys.stderr)
                stats["etiquetas"] += 1
            elif has_nmotor and has_netiqueta:
                dst = motores_dir / img_path.name
                shutil.copy2(str(img_path), str(dst))
                print(f"  [MIXTO→MOTOR] {img_path.name} (nmotor+netiqueta)", file=sys.stderr)
                stats["motores"] += 1
            else:
                dst = no_detect_dir / img_path.name
                shutil.copy2(str(img_path), str(dst))
                print(f"  [SIN_DET] {img_path.name}", file=sys.stderr)
                stats["sin_deteccion"] += 1
        else:
            frame = cv2.imread(str(img_path))
            if frame is None:
                print(f"  [SKIP] {img_path.name} (no se pudo leer)", file=sys.stderr)
                stats["omitido"] += 1
                continue

            h, w = frame.shape[:2]
            scale = min(800 / w, 600 / h, 1.0)
            if scale < 1:
                disp = cv2.resize(frame, (int(w * scale), int(h * scale)))
            else:
                disp = frame.copy()

            overlay = disp.copy()
            cv2.rectangle(overlay, (0, 0), (disp.shape[1], 50), (20, 20, 20), -1)
            cv2.addWeighted(overlay, 0.3, disp, 0.7, 0, disp)
            cv2.putText(disp, f"{img_path.name}  ({stats['motores']+stats['etiquetas']+1}/{len(images)})",
                        (10, 32), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            cv2.imshow("Clasificar", disp)
            key = cv2.waitKey(0) & 0xFF

            if key == ord("m"):
                dst = motores_dir / img_path.name
                shutil.copy2(str(img_path), str(dst))
                print(f"  [MOTOR]    {img_path.name}", file=sys.stderr)
                stats["motores"] += 1
            elif key == ord("e"):
                dst = etiquetas_dir / img_path.name
                shutil.copy2(str(img_path), str(dst))
                print(f"  [ETIQUETA] {img_path.name}", file=sys.stderr)
                stats["etiquetas"] += 1
            elif key == ord("s"):
                print(f"  [SALTAR]   {img_path.name}", file=sys.stderr)
                stats["omitido"] += 1
            elif key == 27:
                print("  [ESC] Cancelado", file=sys.stderr)
                break
            else:
                dst = no_detect_dir / img_path.name
                shutil.copy2(str(img_path), str(dst))
                print(f"  [NO_CLASIF] {img_path.name}", file=sys.stderr)
                stats["sin_deteccion"] += 1

    cv2.destroyAllWindows()
    print(file=sys.stderr)
    for k, v in stats.items():
        print(f"  {k}: {v}", file=sys.stderr)


if __name__ == "__main__":
    main()
