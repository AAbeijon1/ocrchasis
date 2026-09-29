"""Impresión de etiquetas en la Zebra vía ZPL por TCP raw (puerto 9100).

La etiqueta es 50x25 mm a 203 dpi (8 dots/mm) => 400x200 dots.
El ZPL se manda por socket y la impresora imprime sola al recibir ^XZ.

Calibración de media: en rollos con gap (etiquetas separadas) la impresora usa
el sensor de hueco; si no está calibrado, cada impresión avanza ^LL fijo y
acumula error => desfasaje progresivo. Enviamos ~JC (calibrate) al inicio de
cada trabajo para que el sensor aprenda el pitch real del rollo.
"""

import logging
import socket

from app.config import (
    ZEBRA_HOST,
    ZEBRA_PORT,
    ZEBRA_LABEL_W_MM,
    ZEBRA_LABEL_H_MM,
    ZEBRA_GAP_MM,
    ZEBRA_MEDIA_TYPE,
    ZEBRA_CALIBRATE,
)

log = logging.getLogger("motor-inspection")

_DPI = 203
_DOTS_PER_MM = _DPI / 25.4

# Margen interior de la etiqueta (mm) para que el contenido no quede pegado al borde
_MARGIN_MM = 2


def _dots(mm: float) -> int:
    return int(round(mm * _DOTS_PER_MM))


def _safe(text: str, max_len: int = 40) -> str:
    """Limpia el texto para ZPL (solo ASCII imprimible, sin ^ ni ~ que son comandos)."""
    if not text:
        return ""
    out = []
    for ch in str(text):
        if ch in ("^", "~"):
            continue
        code = ord(ch)
        if 32 <= code <= 126:
            out.append(ch)
    cleaned = "".join(out)
    return cleaned[:max_len]


def build_label_zpl(motor_text: str, barcode_text: str | None = None) -> str:
    """Genera el ZPL de una etiqueta de motor: texto + barcode Code128 + texto humano.

    Etiqueta 50x25 mm => 400x200 dots.
    El rollo tiene GAP entre etiquetas: usamos media tracking ^MN N (gap) para que
    la impresora detecte el hueco con su sensor y se alinee al inicio de cada
    etiqueta de forma autónoma (^LL = largo de la etiqueta real).
    """
    w_dots = _dots(ZEBRA_LABEL_W_MM)
    label_h_dots = _dots(ZEBRA_LABEL_H_MM)         # área imprimible de la etiqueta
    margin = _dots(_MARGIN_MM)
    motor = _safe(motor_text)
    bc_val = _safe(barcode_text or motor_text or "")

    media = "N" if ZEBRA_MEDIA_TYPE == "gap" else "C"

    # Terceras partes verticales del área de la etiqueta
    usable = label_h_dots - 2 * margin
    third = usable // 3
    motor_y = margin
    motor_h = min(third - 8, 48)
    bc_y = margin + third + 8
    bc_h = max(28, third - 24)
    txt_y = label_h_dots - margin - 16
    txt_h = 14

    zpl = []
    if ZEBRA_CALIBRATE:
        zpl.append("~JC")
    zpl.append("^XA")
    zpl.append(f"^PW{w_dots}")
    zpl.append(f"^LL{label_h_dots}")   # largo de la etiqueta (el sensor detecta el gap)
    zpl.append(f"^MN{media}")
    zpl.append("^LT0")
    if motor:
        zpl.append(f"^FO{margin},{motor_y}^A0N,{motor_h},{motor_h}^FD{motor}^FS")
    if bc_val:
        zpl.append(f"^FO{margin},{bc_y}^BCN,{bc_h},Y,N,N^FD{bc_val}^FS")
        zpl.append(f"^FO{margin},{txt_y}^A0N,{txt_h},{txt_h}^FD{bc_val}^FS")
    zpl.append("^XZ")
    return "".join(zpl)


def print_zebra_label(motor_text: str, barcode_text: str | None = None) -> bool:
    """Manda el ZPL a la impresora. Devuelve True si se envió OK (no espera el papel)."""
    zpl = build_label_zpl(motor_text, barcode_text)
    try:
        with socket.create_connection((ZEBRA_HOST, ZEBRA_PORT), timeout=10) as sock:
            sock.sendall(zpl.encode("ascii"))
        log.info("Zebra: etiqueta enviada a %s:%s (motor=%s)", ZEBRA_HOST, ZEBRA_PORT, motor_text)
        return True
    except Exception as e:
        log.warning("Zebra print failed: %s", e)
        return False


def realign_media(feed_labels: int = 3) -> bool:
    """Calibra el sensor de gap y avanza el rollo hasta una zona limpia.

    Uso: cuando el rollo quedó desalineado o con impresiones parciales (colas de
    etiquetas viejas en el margen). Envía ~JC (calibra el pitch real) en un job
    separado y luego `feed_labels` etiquetas en blanco para empujar cualquier
    residuo fuera del cabezal y quedar posicionados en el borde de una etiqueta.
    """
    # ~JC = calibrate media: la Zebra mide el pitch real (etiqueta+gap) y alinea.
    # Se envía SOLO (job separado) para no descolocar el siguiente formato.
    try:
        with socket.create_connection((ZEBRA_HOST, ZEBRA_PORT), timeout=10) as sock:
            sock.sendall(b"~JC")
            sock.sendall(b"\n")
        log.info("Zebra: ~JC calibrado en %s:%s", ZEBRA_HOST, ZEBRA_PORT)
    except Exception as e:
        log.warning("Zebra ~JC failed: %s", e)
        return False

    # Avanzar etiquetas en blanco para descartar residuo y quedar en borde limpio.
    blanks = "^XA^FS^XZ" * max(0, feed_labels)
    try:
        with socket.create_connection((ZEBRA_HOST, ZEBRA_PORT), timeout=10) as sock:
            sock.sendall(blanks.encode("ascii"))
        log.info("Zebra: media avanzada (feed=%s) en %s:%s", feed_labels, ZEBRA_HOST, ZEBRA_PORT)
        return True
    except Exception as e:
        log.warning("Zebra feed failed: %s", e)
        return False