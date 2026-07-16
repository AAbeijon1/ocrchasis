import cv2
import numpy as np
from pyzbar.pyzbar import decode, ZBarSymbol

_SYMBOLS = [ZBarSymbol.CODE128, ZBarSymbol.CODE39, ZBarSymbol.EAN13,
            ZBarSymbol.EAN8, ZBarSymbol.UPCA, ZBarSymbol.UPCE,
            ZBarSymbol.I25, ZBarSymbol.CODABAR, ZBarSymbol.CODE93,
            ZBarSymbol.QRCODE, ZBarSymbol.PDF417]


def leer_barcode(frame: np.ndarray) -> str | None:
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    for proc in _preprocesar(gray):
        res = _decodificar(proc)
        if res:
            return res

    res = _rotar_y_decodificar(gray)
    if res:
        return res

    res = _opencv_detector(gray)
    if res:
        return res

    return None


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


def _decodificar(imagen):
    try:
        res = decode(imagen, symbols=_SYMBOLS)
        if res:
            return res[0].data.decode("utf-8", errors="replace")
    except cv2.error:
        pass
    return None


def _rotar_y_decodificar(gray):
    h, w = gray.shape
    mejor_angulo = 0
    mejor_grad = 0

    for angulo in range(-90, 91, 10):
        M = cv2.getRotationMatrix2D((w / 2, h / 2), angulo, 1.0)
        rot = cv2.warpAffine(gray, M, (w, h), borderMode=cv2.BORDER_REPLICATE)

        res = _decodificar(rot)
        if res:
            return res

        grad = np.mean(np.abs(cv2.Sobel(rot, cv2.CV_32F, 1, 0, ksize=3)))
        if grad > mejor_grad:
            mejor_grad = grad
            mejor_angulo = angulo

    for angulo in np.arange(mejor_angulo - 10, mejor_angulo + 10.1, 1):
        M = cv2.getRotationMatrix2D((w / 2, h / 2), angulo, 1.0)
        rot = cv2.warpAffine(gray, M, (w, h), borderMode=cv2.BORDER_REPLICATE)
        res = _decodificar(rot)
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
