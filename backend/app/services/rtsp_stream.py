"""Captura RTSP server-side: alimenta el InspectionEngine y expone el último frame (MJPEG).

Con RTSP activo, el motor recibe frames del servidor (no del navegador), así una
cámara fija puede controlar la cinta. La lógica del motor no cambia: solo cambia
de dónde vienen los frames (hoy: navegador por WS; con esto: RTSP).

Transporte: se fuerza TCP (-rtsp_transport tcp) porque OpenCV usa RTP/UDP por
defecto, que no funciona tras NAT/túneles (ej. SSH reverse) ni en redes que
bloquean UDP. La lectura de frames se hace con un subprocess de ffmpeg que
vuelca rawvideo (BGR) por pipe.
"""

import subprocess
import threading
import time
import logging

import cv2
import numpy as np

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

    def _open_ffmpeg(self, url):
        probe = subprocess.run(
            [
                "ffprobe", "-v", "error",
                "-select_streams", "v:0",
                "-show_entries", "stream=width,height,r_frame_rate",
                "-of", "csv=p=0:s=x",
                "-rtsp_transport", "tcp",
                "-timeout", "8000000",
                url,
            ],
            capture_output=True, text=True, timeout=25,
        )
        if probe.returncode != 0:
            raise RuntimeError("ffprobe no pudo abrir el stream")
        parts = probe.stdout.strip().split("x")
        if len(parts) != 3:
            raise RuntimeError(f"formato inesperado de ffprobe: {probe.stdout.strip()!r}")
        w, h = int(parts[0]), int(parts[1])
        num, _, den = parts[2].partition("/")
        fps = int(num) / (int(den) if den else 1)
        log.info("RTSP ffprobe OK: %dx%d @ %.1f fps", w, h, fps)
        cmd = [
            "ffmpeg", "-hide_banner", "-loglevel", "error",
            "-rtsp_transport", "tcp",
            "-i", url,
            "-f", "rawvideo", "-pix_fmt", "bgr24",
            "-an", "-sn", "-r", "10",
            "pipe:1",
        ]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=10 ** 7)
        self._ff_size = (w, h, w * h * 3)
        return proc

    def _read_frame(self, proc):
        w, h, n = self._ff_size
        buf = bytearray()
        while len(buf) < n:
            chunk = proc.stdout.read(n - len(buf))
            if not chunk:
                return None
            buf.extend(chunk)
        return np.frombuffer(bytes(buf), dtype=np.uint8).reshape(h, w, 3)

    def _run(self, url):
        # empezar de cero: buscar el motor desde el principio
        try:
            get_engine().reset()
        except Exception:
            pass
        proc = None
        try:
            while not self._stop.is_set():
                if proc is None or proc.poll() is not None:
                    try:
                        proc = self._open_ffmpeg(url)
                        with self._lock:
                            self._error = None
                    except Exception as e:
                        with self._lock:
                            self._error = f"No se pudo abrir el RTSP: {e}"
                        log.warning("RTSP open error: %s", e)
                        time.sleep(2)
                        continue
                frame = self._read_frame(proc)
                if frame is None:
                    # se cortó el stream: reconectar
                    try:
                        proc.terminate()
                    except Exception:
                        pass
                    proc = None
                    time.sleep(1)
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
            if proc is not None:
                try:
                    proc.terminate()
                except Exception:
                    pass


# singleton del proceso
_rtsp = RtspManager()


def get_rtsp() -> RtspManager:
    return _rtsp