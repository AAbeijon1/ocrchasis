import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import cv2
from ultralytics import YOLO
from app.config import MODEL_PATH, DETECTION_CONFIDENCE

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".tiff", ".webp"}

folders = [
    Path("backend/uploads"),
    Path("outputs_test"),
]

all_images = []
for folder in folders:
    if folder.exists():
        for f in sorted(folder.glob("*")):
            if f.suffix.lower() in IMAGE_EXTENSIONS:
                all_images.append(f)

for f in Path(".").glob("*.jpg"):
    if f.suffix.lower() in IMAGE_EXTENSIONS:
        all_images.append(f)

print(f"Total images: {len(all_images)}")
print(f"{'='*80}")
print(f"{'Image':<30s} {'nmotor':>7s} {'conf':>8s} {'all_classes':>30s}")
print(f"{'='*80}")

model = YOLO(str(Path(MODEL_PATH).resolve()))
nmotor_confs = []

for img_path in all_images:
    frame = cv2.imread(str(img_path))
    if frame is None:
        print(f"{img_path.name:<30s} {'ERROR':>7s}")
        continue

    results = model(frame, conf=0.01, verbose=False)
    if results and results[0].boxes is not None:
        r = results[0]
        all_classes = []
        nmotor_conf = None
        for cls_id, conf in zip(r.boxes.cls, r.boxes.conf):
            label = model.names[int(cls_id.item())]
            c = round(float(conf), 4)
            all_classes.append(f"{label}={c:.4f}")
            if label == "nmotor":
                nmotor_conf = c
                nmotor_confs.append(c)

        nmotor_str = f"{nmotor_conf:.4f}" if nmotor_conf is not None else "-"
        all_str = ", ".join(all_classes)
        print(f"{img_path.name:<30s} {nmotor_str:>7s} {'':8s} {all_str}")
    else:
        print(f"{img_path.name:<30s} {'NO DET':>7s}")

print(f"\n{'='*80}")
print(f"nmotor confidence summary:")
if nmotor_confs:
    print(f"  count:    {len(nmotor_confs)}")
    print(f"  min:      {min(nmotor_confs):.4f}")
    print(f"  max:      {max(nmotor_confs):.4f}")
    print(f"  mean:     {sum(nmotor_confs)/len(nmotor_confs):.4f}")
    print(f"  sorted:   {[f'{c:.4f}' for c in sorted(nmotor_confs)]}")
else:
    print("  No nmotor detections found")
