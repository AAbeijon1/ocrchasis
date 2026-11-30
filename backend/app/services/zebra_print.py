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
import time

from app.config import (
    ZEBRA_HOST,
    ZEBRA_PORT,
    ZEBRA_LABEL_W_MM,
    ZEBRA_LABEL_H_MM,
    ZEBRA_GAP_MM,
    ZEBRA_MEDIA_TYPE,
    ZEBRA_CALIBRATE,
    ZEBRA_BARCODE_MODULE,
)
from app.services.label_text import normalize_motor

log = logging.getLogger("motor-inspection")

_DPI = 203
_DOTS_PER_MM = _DPI / 25.4

# Margen interior de la etiqueta (mm) para que el contenido no quede pegado al borde
_MARGIN_MM = 2


def _dots(mm: float) -> int:
    return int(round(mm * _DOTS_PER_MM))


def _zpl_escape(text: str) -> str:
    """Escapa datos de campo para ZPL usando ^FH (hex) cuando hace falta.

    Con la regla de impresión los datos ya son ASCII imprimible, pero pueden
    contener '^', '~' o '_' que ZPL interpreta como comandos/indicador. Se
    codifican como _HH para no perder ningún carácter.
    """
    out = []
    for ch in text:
        code = ord(ch)
        if ch in "^~_" or code < 32 or code > 126:
            out.append(f"_{code:02X}")
        else:
            out.append(ch)
    return "".join(out)


def build_label_zpl(motor_text: str, barcode_text: str | None = None,
                    caption: str | None = None) -> str:
    """Genera el ZPL de una etiqueta de motor: texto + barcode Code128 + texto humano.

    Rollo real (medido): etiqueta 53.5x25 mm, gap 2.9 mm.
    Estrategia anti-desfase: la impresora avanza exactamente ^LL por trabajo, así
    que ^LL se setea al PITCH total (alto + gap). El contenido se dibuja solo
    dentro de la etiqueta (primeros 200 dots) y el gap queda al final sin
    imprimir => cada impresión avanza una etiqueta completa y no se acumula error.

    `caption` es opcional (ej. "CASO 1" para una hoja de prueba); no forma parte
    del número impreso.
    """
    w_dots = _dots(ZEBRA_LABEL_W_MM)                       # ancho real (53.5mm)
    label_h_dots = _dots(ZEBRA_LABEL_H_MM)                 # alto etiqueta (25mm)
    pitch_h_dots = _dots(ZEBRA_LABEL_H_MM + ZEBRA_GAP_MM)  # avance por etiqueta (27.9mm)
    margin = _dots(_MARGIN_MM)
    motor = normalize_motor(motor_text)[0]
    bc_val = normalize_motor(barcode_text if barcode_text is not None else motor_text)[0]
    # El caption es texto propio (no el número grabado): se mantiene tal cual,
    # solo se escapa para ZPL.
    cap = caption or ""

    media = "C" if ZEBRA_MEDIA_TYPE == "continuous" else "N"

    # Terceras partes verticales del área de la etiqueta
    usable = label_h_dots - 2 * margin
    third = usable // 3
    motor_y = margin
    motor_h = min(third - 8, 48)
    bc_y = margin + third + 8
    bc_h = max(29, int(round((third - 24) * 1.05)))  # ~5% mas alto
    txt_y = label_h_dots - margin - 16
    txt_h = 15  # ~5% mas grande que 14

    zpl = []
    if ZEBRA_CALIBRATE:
        zpl.append("~JC")
    zpl.append("^XA")
    zpl.append(f"^PW{w_dots}")
    zpl.append(f"^LL{pitch_h_dots}")   # avance = pitch real (etiqueta + gap)
    zpl.append(f"^MN{media}")
    zpl.append("^LT0")
    if cap:
        zpl.append(f"^FO{margin},2^A0N,12,12^FH^FD{_zpl_escape(cap)}^FS")
    if motor:
        zpl.append(f"^FO{margin},{motor_y}^A0N,{motor_h},{motor_h}^FH^FD{_zpl_escape(motor)}^FS")
    if bc_val:
        # Ancho de módulo angosto (^BY) para que el barcode no ocupe todo el ancho
        # y quede quiet-zone a los lados; centrado horizontalmente.
        module = ZEBRA_BARCODE_MODULE
        bc_est_w = (11 * len(bc_val) + 35) * module
        bc_x = max(margin, (w_dots - bc_est_w) // 2)
        zpl.append(f"^BY{module},2,{bc_h}")
        zpl.append(f"^FO{bc_x},{bc_y}^BCN,{bc_h},Y,N,N^FH^FD{_zpl_escape(bc_val)}^FS")
        zpl.append(f"^FO{margin},{txt_y}^A0N,{txt_h},{txt_h}^FH^FD{_zpl_escape(bc_val)}^FS")
    zpl.append("^XZ")
    return "".join(zpl)


def print_zebra_label(motor_text: str, barcode_text: str | None = None,
                      retries: int = 2, caption: str | None = None) -> bool:
    """Manda el ZPL a la impresora. Devuelve True si se envió OK (no espera el papel).

    Reintenta ante cortes/timeouts de red (la conexión WiFi de la Zebra es
    intermitente). Si todos los intentos fallan, devuelve False y loguea.

    Antes de imprimir aplica la regla de caracteres (label_text.normalize_motor)
    y deja constancia de los caracteres no ASCII omitidos.
    """
    motor, omitted = normalize_motor(motor_text)
    if omitted:
        log.warning(
            "Zebra: caracteres no ASCII omitidos en motor %r: %r (no se sustituyen)",
            motor_text, omitted,
        )
    if not motor:
        log.error("Zebra: número de motor vacío tras normalizar (%r); no se imprime", motor_text)
        return False

    zpl = build_label_zpl(motor_text, barcode_text, caption=caption)
    data = zpl.encode("ascii")
    last_err = None
    for attempt in range(1, retries + 1):
        try:
            with socket.create_connection((ZEBRA_HOST, ZEBRA_PORT), timeout=5) as sock:
                sock.sendall(data)
            log.info("Zebra: etiqueta enviada a %s:%s (motor=%s intento=%s)",
                     ZEBRA_HOST, ZEBRA_PORT, motor_text, attempt)
            return True
        except Exception as e:
            last_err = e
            log.warning("Zebra print intento %s/%s fallo: %s", attempt, retries, e)
            time.sleep(0.4)
    log.error("Zebra print FAILED tras %s intentos (%s): %s", retries, motor_text, last_err)
    return False


def realign_media(feed_labels: int = 3) -> bool:
    """Avanza el rollo hasta una zona limpia (sin tocar el sensor).

    Envía `feed_labels` etiquetas en blanco con el pitch real para empujar
    cualquier residuo fuera del cabezal y quedar posicionados en el borde de una
    etiqueta nueva. No usa ~JC (en continuous puede colgar la impresora).
    """
    pitch_h_dots = _dots(ZEBRA_LABEL_H_MM + ZEBRA_GAP_MM)
    w_dots = _dots(ZEBRA_LABEL_W_MM)
    blank = f"^XA^PW{w_dots}^LL{pitch_h_dots}^FS^XZ"
    blanks = blank * max(0, feed_labels)
    try:
        with socket.create_connection((ZEBRA_HOST, ZEBRA_PORT), timeout=10) as sock:
            sock.sendall(blanks.encode("ascii"))
        log.info("Zebra: media avanzada (feed=%s) en %s:%s", feed_labels, ZEBRA_HOST, ZEBRA_PORT)
        return True
    except Exception as e:
        log.warning("Zebra feed failed: %s", e)
        return False