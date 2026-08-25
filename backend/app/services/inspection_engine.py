"""Motor de inspección en tiempo real (agnóstico a la fuente de frames).

Hoy lo alimenta el WebSocket del navegador (cámara/webcam del celular);
mañana se puede alimentar de una IP camera/RTSP o señal de PLC sin cambios
en la lógica: solo hay que llamar a submit_frame() con cada frame.

Máquina de estados:
  DETECTING_MOTOR -> OCR_MOTOR -> MOTOR_READ -> DETECTING_ETIQUETA
  -> OCR_ETIQUETA -> RESULT -> COOLDOWN -> (vuelve a DETECTING_MOTOR)
"""

import threading
import time

import cv2
import numpy as np

from app.config import (
    DETECTION_CONFIDENCE,
    MOTOR_CONFIRM_FRAMES,
    ETIQUETA_CONFIRM_FRAMES,
    ETIQUETA_CONFIDENCE,
    COOLDOWN_SEC,
)

_MOTOR_CONF = {"nmotor": DETECTION_CONFIDENCE}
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
        self._last_rect = None
        self._cooldown_until = 0.0
        self._busy = False
        self._phase_start = time.time()
        # Estado expuesto al cliente
        self.message = "Esperando el MOTOR..."
        self.motor_text = ""
        self.etiqueta_text = ""
        self.barcode_text = ""
        self.match = None
        self.boxes = []
        self.timings = {}

    # Reset()

    def reset(self):
        with self._lock:
            self._reset()

    def _set_phase(self, name):
        self._phase = name
        self._phase_start = time.time()

    # --------------------------------------------------------------- snapshot
    def _snapshot(self):
        return {
            "phase": self._phase,
            "message": self.message,
            "state": self._phase,
            "motor_text": self.motor_text,
            "etiqueta_text": self.etiqueta_text,
            "barcode_text": self.barcode_text,
            "match": self.match,
            "boxes": self.boxes,
            "timings": self.timings,
        }

    # --------------------------------------------------------------- submit
    def submit_frame(self, frame):
        with self._lock:
            if self._busy:
                return self._snapshot()

            now = time.time()
            if self._phase == "RESULT" or self._phase == "COOLDOWN":
                if now < self._cooldown_until:
                    return self._snapshot()
                self._set_phase("DETECTING_MOTOR")
                self._cooldown_until = 0.0
                self.message = "DETECTANDO MOTOR..."
                self.boxes = []

            if self._phase == "DETECTING_MOTOR":
                self._detect(frame, "nmotor", _MOTOR_CONF, "MOTOR", "OCR_MOTOR")
            elif self._phase == "MOTOR_READ":
                # Esperamos a que la cámara muestre la etiqueta en el siguiente frame
                self._set_phase("DETECTING_ETIQUETA")
                self.message = "DETECTANDO ETIQUETA..."
                self._detect(frame, "netiqueta", _ETIQUETA_CONF, "ETIQUETA", "OCR_ETIQUETA")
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
            # si falla, volver a detectar sin tumbar el motor
            pass
        finally:
            with self._lock:
                self._busy = False

    def _ocr_motor(self):
        from app.services.openrouter_ocr import inspect_bbox

        frame = self._frozen
        bbox = self._frozen_bbox
        result = inspect_bbox(frame, bbox.model_dump())
        motor_text = result["motor_number"] if result["is_motor"] else ""

        with self._lock:
            if motor_text:
                self.motor_text = motor_text
                self.message = f"NUMERO DE CHASIS: {motor_text}"
                self._set_phase("MOTOR_READ")
            else:
                self.message = "NO SE LEYO EL MOTOR - REENCUADRE"
                self._set_phase("DETECTING_MOTOR")
                self.boxes = []

    def _ocr_etiqueta(self, bbox):
        from app.services.barcode_service import leer_barcode_roi, leer_barcode

        frame = self._frozen
        barcode = leer_barcode_roi(frame, bbox.model_dump(), timeout=2.0)
        if not barcode:
            barcode = leer_barcode(frame, timeout=1.0)

        with self._lock:
            if not barcode:
                self.message = "NO SE LEYO LA ETIQUETA (SIN BARCODE) - REENCUADRE"
                self._set_phase("DETECTING_ETIQUETA")
                self.boxes = []
                return

            self.barcode_text = barcode
            motor = self.motor_text
            if motor:
                a = barcode.replace(" ", "").replace("\t", "").upper()
                b = motor.replace(" ", "").replace("\t", "").upper()
                if a and b:
                    from difflib import SequenceMatcher
                    ratio = SequenceMatcher(None, a, b).ratio()
                    self.match = ratio >= 0.85
                    self.message = f"COINCIDE ✓ {barcode}" if self.match else f"NO COINCIDE ✗ ({barcode} vs {motor})"
                else:
                    self.match = None
                    self.message = f"BARCODE: {barcode}"
            else:
                self.match = None
                self.message = f"BARCODE: {barcode}"

            self._set_phase("RESULT")
            self._cooldown_until = time.time() + COOLDOWN_SEC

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