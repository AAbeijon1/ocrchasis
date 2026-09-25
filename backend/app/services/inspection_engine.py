"""Motor de inspección en tiempo real (agnóstico a la fuente de frames).

Hoy lo alimenta el WebSocket del navegador (cámara/webcam del celular);
mañana se puede alimentar de una IP camera/RTSP o señal de PLC sin cambios
en la lógica: solo hay que llamar a submit_frame() con cada frame.

Máquina de estados:
  DETECTING_MOTOR -> OCR_MOTOR -> CONFIRM_MOTOR -> DETECTING_ETIQUETA
  -> OCR_ETIQUETA -> RESULT -> COOLDOWN -> (vuelve a DETECTING_MOTOR)
"""

import threading
import time

import cv2
import numpy as np

from app.config import (
    MOTOR_CONFIDENCE,
    MOTOR_CONFIRM_FRAMES,
    ETIQUETA_CONFIRM_FRAMES,
    ETIQUETA_CONFIDENCE,
    COOLDOWN_SEC,
)

_MOTOR_CONF = {"nmotor": MOTOR_CONFIDENCE}
_ETIQUETA_CONF = {"netiqueta": ETIQUETA_CONFIDENCE}


class InspectionEngine:
    def __init__(self):
        self._lock = threading.RLock()
        self._reset()

    # ---------------------------------------------------------------- reset
    def _reset(self):
        self._phase = "DETECTING_MOTOR"   # nombre de la fase actual
        self._confirm = 0                  # frames consecutivos con box
        self._frozen = None                # frame numpy congelado para OCR
        self._frozen_bbox = None
        self._frame_buffer = []            # últimos frames con detección (para collage)
        self._last_rect = None
        self._cooldown_until = 0.0
        self._busy = False
        self._phase_start = time.time()
        self._motor_img = None
        self._etiqueta_img = None
        self._saved_session_id = None
        self._do_print = False
        # Estado expuesto al cliente
        self.message = "Esperando el MOTOR..."
        self.step = "MOTOR"
        self.motor_text = ""
        self.etiqueta_text = ""
        self.label_text = ""            # texto impreso de la etiqueta (OCR LLM)
        self.barcode_text = ""
        self.match = None
        self.boxes = []
        self.timings = {}
        self.session_id = None
        self.motor_image_url = None
        self.etiqueta_image_url = None
        self.motor_preview = None       # base64 JPEG del crop del motor para confirmar
        self.frame_w = 0
        self.frame_h = 0

    # Reset()

    def reset(self):
        with self._lock:
            self._reset()

    # ------------------------------------------------------------ confirmación
    def confirm_motor(self):
        """El operador dio el OK con la preview: pasar a buscar la etiqueta."""
        with self._lock:
            if self._phase != "CONFIRM_MOTOR":
                return
            self._set_phase("DETECTING_ETIQUETA")
            self.step = "ETIQUETA"
            self.message = "MOTOR OK · AHORA DETECTANDO LA ETIQUETA..."
            self.boxes = []
            self._confirm = 0
            self._last_rect = None
            self._frame_buffer = []

    def reject_motor(self):
        """Detección falsa: volver a buscar el motor desde cero."""
        with self._lock:
            self._set_phase("DETECTING_MOTOR")
            self.step = "MOTOR"
            self.message = "DETECCION DESCARTADA - REENCUADRE"
            self.motor_text = ""
            self.motor_preview = None
            self._motor_img = None
            self._frame_buffer = []
            self.boxes = []
            self._confirm = 0
            self._last_rect = None

    def _make_preview(self, frame, bbox, max_w=320):
        """Crop del motor (con margen) en base64 JPEG para mostrar en el frontend."""
        import base64

        h, w = frame.shape[:2]
        x1 = max(0, int(bbox["x1"]) - int((bbox["x2"] - bbox["x1"]) * 0.15))
        y1 = max(0, int(bbox["y1"]) - int((bbox["y2"] - bbox["y1"]) * 0.25))
        x2 = min(w, int(bbox["x2"]) + int((bbox["x2"] - bbox["x1"]) * 0.15))
        y2 = min(h, int(bbox["y2"]) + int((bbox["y2"] - bbox["y1"]) * 0.10))
        crop = frame[y1:y2, x1:x2]
        if crop.size == 0:
            return None
        ch, cw = crop.shape[:2]
        if cw > max_w:
            scale = max_w / cw
            crop = cv2.resize(crop, (max_w, max(1, int(ch * scale))))
        ok, buf = cv2.imencode(".jpg", crop, [cv2.IMWRITE_JPEG_QUALITY, 80])
        if not ok:
            return None
        return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode("ascii")

    def _set_phase(self, name):
        self._phase = name
        self._phase_start = time.time()

    # --------------------------------------------------------------- snapshot
    def _snapshot(self):
        return {
            "phase": self._phase,
            "message": self.message,
            "step": self.step,
            "state": self._phase,
            "motor_text": self.motor_text,
            "etiqueta_text": self.etiqueta_text,
            "label_text": self.label_text,
            "barcode_text": self.barcode_text,
            "match": self.match,
            "boxes": self.boxes,
            "timings": self.timings,
            "session_id": self.session_id,
            "motor_image_url": self.motor_image_url,
            "etiqueta_image_url": self.etiqueta_image_url,
            "motor_preview": self.motor_preview,
            "do_print": self._do_print,
            "frame_w": self.frame_w,
            "frame_h": self.frame_h,
        }

    # --------------------------------------------------------------- submit
    def submit_frame(self, frame):
        with self._lock:
            if self._busy:
                return self._snapshot()

            h, w = frame.shape[:2]
            self.frame_w = w
            self.frame_h = h

            # Si quedamos en OCR_* sin estar ocupados (el thread del OCR murió por
            # excepción o se perdió), volvemos a un estado manejable en vez de
            # quedarnos colgados en "PROCESANDO..." para siempre.
            if self._phase == "OCR_MOTOR":
                self._set_phase("DETECTING_MOTOR")
                self.message = "NO SE LEYO EL MOTOR - REENCUADRE"
                self.boxes = []
            elif self._phase == "OCR_ETIQUETA":
                self._set_phase("DETECTING_ETIQUETA")
                self.message = "NO SE LEYO LA ETIQUETA - REENCUADRE"
                self.boxes = []

            now = time.time()
            if self._phase == "RESULT" or self._phase == "COOLDOWN":
                if now < self._cooldown_until:
                    return self._snapshot()
                self._set_phase("DETECTING_MOTOR")
                self._cooldown_until = 0.0
                self.message = "DETECTANDO MOTOR..."
                self.step = "MOTOR"
                self.boxes = []
                # limpiar resultado previo para la próxima pieza
                self._motor_img = None
                self._etiqueta_img = None
                self._frame_buffer = []
                self.motor_text = ""
                self.etiqueta_text = ""
                self.label_text = ""
                self.barcode_text = ""
                self.match = None
                self.session_id = None
                self.motor_image_url = None
                self.etiqueta_image_url = None
                self.motor_preview = None
                self._do_print = False

            if self._phase == "DETECTING_MOTOR":
                self._detect(frame, "nmotor", _MOTOR_CONF, "MOTOR", "OCR_MOTOR")
            elif self._phase == "CONFIRM_MOTOR":
                # Motor leído: esperamos que el operador confirme con la preview.
                # No procesamos más frames hasta que mande confirm_motor/reject_motor.
                return self._snapshot()
            elif self._phase == "DETECTING_ETIQUETA":
                self._detect(frame, "netiqueta", _ETIQUETA_CONF, "ETIQUETA", "OCR_ETIQUETA")

            return self._snapshot()

    # --------------------------------------------------------------- detect
    def _detect(self, frame, label, conf, label_es, ocr_phase):
        from app.services.yolo_detector import detect

        boxes = detect(frame, class_conf=conf)
        target = [b for b in boxes if b.label == label]
        if not target:
            self._confirm = 0
            self._frame_buffer = []
            self.boxes = []
            self._last_rect = None
            self.message = f"BUSCANDO {label_es}..."
            return
        best = max(target, key=lambda b: b.confidence)

        if self._last_rect is not None and not self._similar(best, self._last_rect):
            self._confirm = 1
        else:
            self._confirm += 1
        self._last_rect = best
        self.boxes = [self._box_dict(best)]

        # acumular hasta 4 frames con la detección para armar el collage de OCR
        self._frame_buffer.append(frame.copy())
        if len(self._frame_buffer) > 4:
            self._frame_buffer = self._frame_buffer[-4:]

        required = MOTOR_CONFIRM_FRAMES if label == "nmotor" else ETIQUETA_CONFIRM_FRAMES
        if self._confirm < required:
            self.message = f"ENFOCANDO {label_es} ({self._confirm}/{required})..."
            return

        # Confirmado: congelar y lanzar OCR en background
        self._frozen = frame.copy()
        self._frozen_bbox = best
        self._confirm = 0
        self._last_rect = None
        self._launch_ocr(label_es, ocr_phase, best)

    # --------------------------------------------------------------- ocr
    def _launch_ocr(self, label_es, ocr_phase, bbox):
        self._set_phase(ocr_phase)
        self.message = f"PROCESANDO {label_es}..."
        self._busy = True
        threading.Thread(
            target=self._run_ocr,
            args=(label_es, ocr_phase, bbox),
            daemon=True,
        ).start()

    def _run_ocr(self, label_es, ocr_phase, bbox):
        try:
            if label_es == "MOTOR":
                self._ocr_motor()
            else:
                self._ocr_etiqueta(bbox)
        except Exception:
            # Si el OCR falla, volver a detectar con mensaje claro (nunca quedarse colgado)
            with self._lock:
                if label_es == "MOTOR":
                    self.message = "NO SE LEYO EL MOTOR - REENCUADRE"
                    self._set_phase("DETECTING_MOTOR")
                else:
                    self.message = "NO SE LEYO LA ETIQUETA - REENCUADRE"
                    self._set_phase("DETECTING_ETIQUETA")
                self.boxes = []
        finally:
            with self._lock:
                self._busy = False

    def _ocr_motor(self):
        from app.services.openrouter_ocr import read_motor_collage

        frames = list(self._frame_buffer) or [self._frozen]
        bbox = self._frozen_bbox
        motor_text = read_motor_collage(frames, bbox.model_dump())

        with self._lock:
            if motor_text:
                self._motor_img = self._frozen
                self.motor_text = motor_text
                self.motor_preview = self._make_preview(self._frozen, bbox.model_dump())
                self.message = f"NUMERO DE CHASIS: {motor_text}"
                self._set_phase("CONFIRM_MOTOR")
            else:
                self.message = "NO SE LEYO EL MOTOR - REENCUADRE"
                self._set_phase("DETECTING_MOTOR")
                self._frame_buffer = []
                self.boxes = []
                self.motor_preview = None

    def _ocr_etiqueta(self, bbox):
        from app.services.openrouter_ocr import read_label_collage

        frames = list(self._frame_buffer) or [self._frozen]
        label_text = read_label_collage(frames, bbox.model_dump())

        with self._lock:
            if not label_text:
                self.message = "NO SE LEYO LA ETIQUETA - REENCUADRE"
                self._set_phase("DETECTING_ETIQUETA")
                self.boxes = []
                return

            self.label_text = label_text
            self.barcode_text = ""
            self._etiqueta_img = self._frozen
            self.message = f"ETIQUETA OK ({label_text})"
            motor = self.motor_text
            similarity = None
            if motor:
                a = label_text.replace(" ", "").replace("\t", "").upper()
                b = motor.replace(" ", "").replace("\t", "").upper()
                if a and b:
                    from difflib import SequenceMatcher
                    ratio = SequenceMatcher(None, a, b).ratio()
                    self.match = ratio >= 0.85
                    similarity = round(ratio, 4)
                    self.message = f"COINCIDE ✓ {label_text}" if self.match else f"NO COINCIDE ✗ ({label_text} vs {motor})"
                else:
                    self.match = None
                    self.message = f"ETIQUETA: {label_text}"
            else:
                self.match = None
                self.message = f"ETIQUETA: {label_text}"

            self._persist(similarity)

            self._set_phase("RESULT")
            self._cooldown_until = time.time() + COOLDOWN_SEC

    def _persist(self, similarity):
        """Guarda imágenes, registros y sesión (match OK o NG). Activa impresión si coincide."""
        if not (self.motor_text and (self.label_text or self.barcode_text)):
            return
        try:
            import uuid
            from pathlib import Path
            from datetime import datetime, timezone

            from app.config import OUTPUT_DIR
            from app.database import SessionLocal
            from app.models import InspectionRecord, ValidationSession
            from app.services.router_helpers import build_image_url

            record_id = str(uuid.uuid4())
            out_dir = Path(OUTPUT_DIR) / record_id
            out_dir.mkdir(parents=True, exist_ok=True)

            if self._motor_img is not None:
                cv2.imwrite(str(out_dir / "motor.jpg"), self._motor_img)
            if self._etiqueta_img is not None:
                cv2.imwrite(str(out_dir / "etiqueta.jpg"), self._etiqueta_img)

            now = datetime.now(timezone.utc)
            db = SessionLocal()
            try:
                session_id = str(uuid.uuid4())
                # source único por evento para que el reporte no agrupe todas las "camara" juntas
                src = f"camara_{session_id[:8]}"
                motor_record = InspectionRecord(
                    id=str(uuid.uuid4()), timestamp=now, source=src,
                    image_path=str(out_dir / "motor.jpg"),
                    chasis_text=self.motor_text, match_status=self.match,
                )
                etiqueta_record = InspectionRecord(
                    id=str(uuid.uuid4()), timestamp=now, source=src,
                    image_path=str(out_dir / "etiqueta.jpg"),
                    label_text=self.label_text, barcode_text=self.barcode_text,
                    judged_text=self.label_text, match_status=self.match,
                )
                db.add(motor_record)
                db.add(etiqueta_record)
                db.flush()
                session = ValidationSession(
                    id=session_id, timestamp=now, source=src,
                    label_id=etiqueta_record.id, motor_id=motor_record.id,
                    barcode_text=self.barcode_text, judged_text=self.label_text,
                    ocr_text=self.label_text, motor_text=self.motor_text,
                    match_result=self.match, similarity=similarity,
                    label_image_url=build_image_url(str(out_dir / "etiqueta.jpg")),
                    motor_image_url=build_image_url(str(out_dir / "motor.jpg")),
                )
                db.add(session)
                db.commit()
                self.session_id = session.id
                self.motor_image_url = build_image_url(str(out_dir / "motor.jpg"))
                self.etiqueta_image_url = build_image_url(str(out_dir / "etiqueta.jpg"))
                # imprimir automáticamente SOLO cuando no coincide (NG)
                self._do_print = (self.match is False)
                if self._do_print:
                    from app.services.zebra_print import print_zebra_label
                    print_zebra_label(self.motor_text, self.label_text or self.barcode_text)
            finally:
                db.close()
        except Exception as e:
            import logging
            logging.getLogger("motor-inspection").warning(f"RT persist failed: {e}")

    # --------------------------------------------------------------- util
    @staticmethod
    def _similar(box_a, box_b):
        # cajas con centros a menos de ~8% del tamaño del frame se consideran la misma
        ax, ay = (box_a.x1 + box_a.x2) / 2, (box_a.y1 + box_a.y2) / 2
        bx, by = (box_b.x1 + box_b.x2) / 2, (box_b.y1 + box_b.y2) / 2
        bw = (box_b.x2 - box_b.x1)
        bh = (box_b.y2 - box_b.y1)
        if bw == 0 or bh == 0:
            return False
        return abs(ax - bx) < bw * 0.25 and abs(ay - by) < bh * 0.25

    @staticmethod
    def _box_dict(b):
        return {
            "x1": b.x1, "y1": b.y1, "x2": b.x2, "y2": b.y2,
            "label": b.label, "confidence": round(b.confidence, 4),
        }


# singleton del proceso
_engine = InspectionEngine()


def get_engine() -> InspectionEngine:
    return _engine