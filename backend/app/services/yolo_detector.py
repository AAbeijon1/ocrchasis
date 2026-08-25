import threading
from pathlib import Path
import numpy as np
from ultralytics import YOLO

from app.config import MODEL_PATH, DETECTION_CONFIDENCE
from app.schemas import BoundingBox


_local = threading.local()


def _get_model() -> YOLO:
    if not hasattr(_local, "model"):
        _local.model = YOLO(str(Path(MODEL_PATH).resolve()))
    return _local.model


def detect(image: np.ndarray, class_conf: dict[str, float] | None = None) -> list[BoundingBox]:
    model = _get_model()
    # el conf del modelo debe ser el mínimo de los umbrales pedidos (si se bajan)
    model_conf = DETECTION_CONFIDENCE
    if class_conf:
        model_conf = min(DETECTION_CONFIDENCE, *class_conf.values())
    results = model(image, conf=model_conf, verbose=False)
    bboxes = []
    if results and results[0].boxes is not None:
        r = results[0]
        for box, cls_id, conf in zip(r.boxes.xyxy, r.boxes.cls, r.boxes.conf):
            x1, y1, x2, y2 = map(int, box.tolist())
            label = model.names[int(cls_id.item())]
            c = round(float(conf), 4)
            if class_conf and label in class_conf:
                if c < class_conf[label]:
                    continue
            bboxes.append(BoundingBox(
                x1=x1, y1=y1, x2=x2, y2=y2,
                label=label,
                confidence=c,
            ))
    return bboxes
