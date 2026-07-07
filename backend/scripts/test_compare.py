import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cv2
from ultralytics import YOLO
from app.config import MODEL_PATH


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def main(folder: str):
    folder_path = Path(folder)
    images = sorted([f for f in folder_path.iterdir() if f.suffix.lower() in IMAGE_EXTENSIONS])
    if not images:
        print(f"No se encontraron imágenes en '{folder}'")
        return

    model = YOLO(str(Path(MODEL_PATH).resolve()))
    nmotor_class_id = next((i for i, n in model.names.items() if n == "nmotor"), None)
    conf = 0.30

    print(f"{'Imagen':20s} {'Path':>7s} {'cv2':>7s} {'Match':>6s}")
    print("-" * 45)

    path_ok = 0
    cv2_ok = 0

    for img_path in images:
        r1 = model(img_path, conf=conf, verbose=False)
        det1 = False
        if r1 and r1[0].boxes is not None:
            for cls_id, c in zip(r1[0].boxes.cls, r1[0].boxes.conf):
                if int(cls_id.item()) == nmotor_class_id and c >= conf:
                    det1 = True
                    break

        frame = cv2.imread(str(img_path))
        if frame is None:
            print(f"{img_path.name:20s} {'ERROR':>7s} {'ERROR':>7s}")
            continue
        r2 = model(frame, conf=conf, verbose=False)
        det2 = False
        if r2 and r2[0].boxes is not None:
            for cls_id, c in zip(r2[0].boxes.cls, r2[0].boxes.conf):
                if int(cls_id.item()) == nmotor_class_id and c >= conf:
                    det2 = True
                    break

        match = "✓" if det1 == det2 else "✗"
        print(f"{img_path.name:20s} {'YES' if det1 else 'NO':>7s} {'YES' if det2 else 'NO':>7s} {match:>6s}")

        if det1:
            path_ok += 1
        if det2:
            cv2_ok += 1

    print()
    print(f"Detectados por path: {path_ok}/{len(images)}")
    print(f"Detectados por cv2:  {cv2_ok}/{len(images)}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python scripts/test_compare.py <ruta_carpeta>")
        sys.exit(1)
    main(sys.argv[1])
