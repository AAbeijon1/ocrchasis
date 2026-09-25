"""Impresión de etiquetas en la Zebra vía ZPL por TCP raw (puerto 9100).

La etiqueta es 50x25 mm a 203 dpi (8 dots/mm) => 400x200 dots.
El ZPL se manda por socket y la impresora imprime sola al recibir ^XZ.
"""

import logging
import socket

from app.config import ZEBRA_HOST, ZEBRA_PORT, ZEBRA_LABEL_W_MM, ZEBRA_LABEL_H_MM

log = logging.getLogger("motor-inspection")

_DPI = 203
_DOTS_PER_MM = _DPI / 25.4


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
    """Genera el ZPL de una etiqueta de motor: texto + barcode Code128 + texto humano."""
    w_dots = _dots(ZEBRA_LABEL_W_MM)
    h_dots = _dots(ZEBRA_LABEL_H_MM)
    motor = _safe(motor_text)
    bc_val = _safe(barcode_text or motor_text or "")

    # Fuente grande para el texto del motor en la parte superior
    font_h = max(25, h_dots // 5)
    # Barcode ocupa el medio; texto humano chico debajo
    bc_h = max(30, h_dots // 3)

    zpl = ["^XA", f"^PW{w_dots}", f"^LL{h_dots}", "^MNN"]
    if motor:
        zpl.append(f"^FO8,8^A0N,{font_h},{font_h}^FD{motor}^FS")
    if bc_val:
        zpl.append(f"^FO8,{h_dots - bc_h - 18}^BCN,{bc_h},Y,N,N^FD{bc_val}^FS")
        zpl.append(f"^FO8,{h_dots - 14}^A0N,14,14^FD{bc_val}^FS")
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