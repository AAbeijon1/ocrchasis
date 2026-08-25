import time

import cv2
import numpy as np
from pyzbar.pyzbar import decode, ZBarSymbol

_SYMBOLS_LINEAR = [ZBarSymbol.CODE128, ZBarSymbol.CODE39, ZBarSymbol.EAN13,
                   ZBarSymbol.EAN8, ZBarSymbol.UPCA, ZBarSymbol.UPCE,
                   ZBarSymbol.I25, ZBarSymbol.CODABAR, ZBarSymbol.CODE93]

_SYMBOLS_2D = [ZBarSymbol.QRCODE, ZBarSymbol.PDF417]

_ESCALAS = (2.0, 3.0)


def leer_barcode(frame: np.ndarray, timeout: float = 2.0) -> str | None:
    """Decodifica un código de barras en el frame completo (multiescala).

    Prefiere códigos alfanuméricos (Code128/39/93/CODABAR) — el número de serie del
    motor tiene letras y solo puede ir en esos, no en EAN/UPC numéricos. Si no hay
    serial, devuelve el primer barcode (EAN) que encuentre.
    """
    deadline = time.perf_counter() + timeout
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    def _scan(proc):
        return _decodificar_prefer_serial(proc)

    # 1) Preprocesamientos a 1x (solo lineales, rápido)
    for proc in _preprocesar(gray):
        if time.perf_counter() > deadline:
            return None
        res = _scan(proc)
        if res:
            return res

    # 2) Multiescala sobre las variantes más útiles (barcodes pequeños)
    variantes = [
        gray,
        cv2.equalizeHist(gray),
        cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(gray),
    ]
    for proc in variantes:
        for escala in _ESCALAS:
            if time.perf_counter() > deadline:
                return None
            res = _scan(_redimensionar(proc, escala))
            if res:
                return res

    # 3) Rotación (gradiente + decode solo en el mejor ángulo)
    res = _rotar_y_decodificar(gray, deadline)
    if res:
        return res

    # 4) Códigos 2D (QR/PDF417) solo sobre el gray, 1x y 2x
    for escala in (1.0, 2.0):
        if time.perf_counter() > deadline:
            return None
        proc = _redimensionar(gray, escala) if escala != 1.0 else gray
        res = _decodificar(proc, _SYMBOLS_2D)
        if res:
            return res

    # 5) Detector OpenCV
    if time.perf_counter() < deadline:
        res = _opencv_detector(gray)
        if res:
            return res

    return None


def leer_barcode_roi(frame: np.ndarray, bbox: dict, timeout: float = 2.0) -> str | None:
    """Recorta la región de la etiqueta (bbox) y decodifica ampliada."""
    x1, y1, x2, y2 = int(bbox["x1"]), int(bbox["y1"]), int(bbox["x2"]), int(bbox["y2"])
    h, w = frame.shape[:2]
    pad_x = int((x2 - x1) * 0.3)
    pad_y = int((y2 - y1) * 0.3)
    x1 = max(0, x1 - pad_x)
    y1 = max(0, y1 - pad_y)
    x2 = min(w, x2 + pad_x)
    y2 = min(h, y2 + pad_y)
    if (x2 - x1) < 12 or (y2 - y1) < 12:
        return None
    roi = frame[y1:y2, x1:x2]

    rh, rw = roi.shape[:2]
    escala = max(1.0, 500.0 / max(rh, rw))
    if escala > 1.0:
        roi = _redimensionar(roi, escala)

    return leer_barcode(roi, timeout=timeout)


def _redimensionar(img, escala):
    if escala == 1.0:
        return img
    h, w = img.shape[:2]
    return cv2.resize(img, (int(round(w * escala)), int(round(h * escala))),
                      interpolation=cv2.INTER_CUBIC)


def _preprocesar(gray):
    yield gray
    yield cv2.equalizeHist(gray)
    yield cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8, 8)).apply(gray)
    yield cv2.createCLAHE(clipLimit=5.0, tileGridSize=(2, 2)).apply(gray)

    for g in (0.7, 1.5):
        yield np.power(gray.astype(float) / 255.0, g).astype(np.uint8)

    p2, p98 = np.percentile(gray, 2), np.percentile(gray, 98)
    yield np.clip((gray.astype(float) - p2) * 255.0 / (p98 - p2 + 1e-6), 0, 255).astype(np.uint8)

    yield cv2.bitwise_not(gray)

    for block, c in ((15, 4), (31, 6), (51, 10), (71, 10)):
        try:
            yield cv2.adaptiveThreshold(gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
                                        cv2.THRESH_BINARY, block, c)
        except cv2.error:
            pass

    _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    yield otsu


_SERIAL_SYMBOLS = [ZBarSymbol.CODE128, ZBarSymbol.CODE39, ZBarSymbol.CODE93, ZBarSymbol.CODABAR]


def _decodificar_prefer_serial(imagen):
    """Decodifica y devuelve un código alfanumérico (Code128/39/93/CODABAR) si existe,
    si no el primero que encuentre."""
    try:
        res = decode(imagen, symbols=_SYMBOLS_LINEAR)
        if res:
            for r in res:
                if r.type in _SERIAL_SYMBOLS:
                    return r.data.decode("utf-8", errors="replace")
            return res[0].data.decode("utf-8", errors="replace")
    except cv2.error:
        pass
    return None


def _decodificar(imagen, symbols=_SYMBOLS_LINEAR):
    try:
        res = decode(imagen, symbols=symbols)
        if res:
            return res[0].data.decode("utf-8", errors="replace")
    except cv2.error:
        pass
    return None


def _rotar_y_decodificar(gray, deadline):
    h, w = gray.shape
    mejor_angulo = 0
    mejor_grad = 0

    # Coarse scan: solo gradiente (rápido, sin decodificar)
    for angulo in range(-90, 91, 10):
        if time.perf_counter() > deadline:
            return None
        M = cv2.getRotationMatrix2D((w / 2, h / 2), angulo, 1.0)
        rot = cv2.warpAffine(gray, M, (w, h), borderMode=cv2.BORDER_REPLICATE)
        grad = np.mean(np.abs(cv2.Sobel(rot, cv2.CV_32F, 1, 0, ksize=3)))
        if grad > mejor_grad:
            mejor_grad = grad
            mejor_angulo = angulo

    # Fine scan alrededor del mejor ángulo (con decode)
    for angulo in np.arange(mejor_angulo - 10, mejor_angulo + 10.1, 1):
        if time.perf_counter() > deadline:
            return None
        M = cv2.getRotationMatrix2D((w / 2, h / 2), angulo, 1.0)
        rot = cv2.warpAffine(gray, M, (w, h), borderMode=cv2.BORDER_REPLICATE)
        res = _decodificar(rot, _SYMBOLS_LINEAR)
        if res:
            return res

    return None


def _opencv_detector(gray):
    detector = cv2.barcode_BarcodeDetector()
    for proc, escala in ((gray, 1.0), (gray, 1.5),
                         (cv2.equalizeHist(gray), 1.0),
                         (cv2.createCLAHE(clipLimit=3.0, tileGridSize=(4, 4)).apply(gray), 1.0)):
        if escala != 1.0:
            h, w = proc.shape
            proc = cv2.resize(proc, (int(w * escala), int(h * escala)),
                              interpolation=cv2.INTER_CUBIC)
        try:
            ret, _, _ = detector.detectAndDecode(cv2.cvtColor(proc, cv2.COLOR_GRAY2BGR))
            if ret and isinstance(ret, str):
                return ret
        except cv2.error:
            pass
    return None
