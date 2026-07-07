import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from app.config import MODEL_PATH, DETECTION_CONFIDENCE
from ultralytics import YOLO

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}


def main(folder: str):
    folder_path = Path(folder)
    if not folder_path.is_dir():
        print(f"Error: '{folder}' no es una carpeta válida")
        sys.exit(1)

    images = sorted([f for f in folder_path.iterdir()
                     if f.suffix.lower() in IMAGE_EXTENSIONS])
    if not images:
        print(f"No se encontraron imágenes en '{folder}'")
        return

    model = YOLO(str(Path(MODEL_PATH).resolve()))
    nmotor_class_id = next((i for i, n in model.names.items() if n == "nmotor"), None)
    if nmotor_class_id is None:
        print("Error: no se encontró la clase 'nmotor' en el modelo")
        return

    total = len(images)
    detections = []
    confidences = []

    for img_path in images:
        results = model(img_path, conf=DETECTION_CONFIDENCE, verbose=False)
        if results and results[0].boxes is not None:
            r = results[0]
            for box, cls_id, conf in zip(r.boxes.xyxy, r.boxes.cls, r.boxes.conf):
                if int(cls_id.item()) == nmotor_class_id:
                    c = round(float(conf), 4)
                    detections.append(img_path.name)
                    confidences.append(c)

    print(f"Total imágenes procesadas: {total}")
    print(f"Imágenes con detección nmotor: {len(detections)}")
    if detections:
        print(f"Precisión promedio: {sum(confidences) / len(confidences):.4f}")
        print(f"Precisión mínima: {min(confidences):.4f}")
        print(f"Precisión máxima: {max(confidences):.4f}")
        print()
        print("Detalles por imagen:")
        for name, c in zip(detections, confidences):
            print(f"  {name} -> nmotor {c:.4f}")
    else:
        print("No se detectó ningún nmotor en las imágenes.")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Uso: python scripts/scan_nmotor.py <ruta_carpeta>")
        sys.exit(1)
    main(sys.argv[1])
