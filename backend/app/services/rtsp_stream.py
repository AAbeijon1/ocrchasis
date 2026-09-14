"""Captura RTSP server-side: alimenta el InspectionEngine y expone el último frame (MJPEG).

Con RTSP activo, el motor recibe frames del servidor (no del navegador), así una
cámara fija puede controlar la cinta. La lógica del motor no cambia: solo cambia
de dónde vienen los frames (hoy: navegador por WS; con esto: RTSP).
"""

import threading
import time
import logging

import cv2

from app.services.inspection_engine import get_engine

log = logging.getLogger("motor-inspection")


class RtspManager:
    def __init__(self):
        self._lock = threading.Lock()
        self._thread = None
        self._stop = threading.Event()
        self._url = None
        self._jpeg = None
        self._frame_w = 0
        self._frame_h = 0
        self._last_feed = 0.0
        self._error = None

    @property
    def active(self):
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    def start(self, url):
        with self._lock:
            if self._thread is not None and self._thread.is_alive():
                return {"success": False, "error": "Ya hay un RTSP activo. Detenelo primero."}
            self._stop.clear()
            self._url = url
            self._error = None
            self._thread = threading.Thread(target=self._run, args=(url,), daemon=True)
            self._thread.start()
            return {"success": True}

    def stop(self):
        with self._lock:
            self._stop.set()
            t = self._thread
            self._thread = None
        if t is not None:
            t.join(timeout=3)
        return {"success": True}

    def status(self):
        with self._lock:
            return {
                "active": self._thread is not None and self._thread.is_alive(),
                "url": self._url,
                "error": self._error,
                "frame": {"w": self._frame_w, "h": self._frame_h},
            }

    def latest_jpeg(self):
        with self._lock:
            return self._jpeg

    def _run(self, url):
        cap = cv2.VideoCapture(url)
        if not cap.isOpened():
            with self._lock:
                self._error = "No se pudo abrir el RTSP"
            return
        # empezar de cero: buscar el motor desde el principio
        try:
            get_engine().reset()
        except Exception:
            pass
        try:
            while not self._stop.is_set():
                ok, frame = cap.read()
                if not ok:
                    time.sleep(0.2)
                    continue
                ok_enc, buf = cv2.imencode(".jpg", frame, [cv2.IMWRITE_JPEG_QUALITY, 80])
                with self._lock:
                    if ok_enc:
                        self._jpeg = buf.tobytes()
                    self._frame_w, self._frame_h = frame.shape[1], frame.shape[0]
                # alimentar el motor a ~10 fps (no es necesario a fps completo)
                now = time.time()
                if now - self._last_feed >= 0.1:
                    self._last_feed = now
                    try:
                        get_engine().submit_frame(frame)
                    except Exception as e:
                        log.warning("RTSP submit error: %s", e)
        finally:
            cap.release()


# singleton del proceso
_rtsp = RtspManager()


def get_rtsp() -> RtspManager:
    return _rtsp