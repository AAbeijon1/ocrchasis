import io
import logging
from datetime import datetime

from fastapi import APIRouter, Response
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas
from reportlab.graphics.barcode import code128
from reportlab.lib.utils import ImageReader
import barcode
from barcode.writer import ImageWriter

from app.schemas import LabelPrintRequest

log = logging.getLogger("motor-inspection")
router = APIRouter(prefix="/api/v1", tags=["inspection"])


@router.post("/label/align")
def align_label():
    """Calibra la Zebra y avanza a una etiqueta nueva (rollo desalineado)."""
    try:
        from app.services.zebra_print import realign_media
        ok = realign_media()
        if ok:
            return {"success": True, "aligned": True}
        return {"success": False, "error": "No se pudo realinear la Zebra"}
    except Exception as e:
        log.warning(f"align_label error: {e}")
        return {"success": False, "error": str(e)}


@router.post("/label/print")
def print_label(req: LabelPrintRequest):
    """Imprime la etiqueta directo en la Zebra (ZPL por TCP), sin PDF ni diálogos."""
    try:
        from app.services.label_text import normalize_motor
        from app.services.zebra_print import print_zebra_label
        motor_raw = (req.motor_text or "").strip()
        if not motor_raw:
            return {"success": False, "error": "Falta el número de motor"}
        # Regla de impresión: se transcribe el grabado tal cual (ASCII), se
        # quitan espacios y se omiten los caracteres no ASCII sin sustituirlos.
        motor, omitted = normalize_motor(motor_raw)
        if not motor:
            return {
                "success": False,
                "error": "El número de motor no contiene caracteres ASCII imprimibles",
                "omitted": omitted,
            }
        # La etiqueta impresa siempre lleva el NÚMERO DE MOTOR (fuente de verdad).
        ok = print_zebra_label(motor, motor)
        if ok:
            return {
                "success": True, "printed": True,
                "normalized_motor": motor, "omitted": omitted,
            }
        return {"success": False, "error": "No se pudo imprimir en la Zebra",
                "normalized_motor": motor, "omitted": omitted}
    except Exception as e:
        log.warning(f"print_label error: {e}")
        return {"success": False, "error": str(e)}


@router.post("/label/generate")
def generate_label(req: LabelPrintRequest):
    try:
        buf = io.BytesIO()
        c = canvas.Canvas(buf, pagesize=(100*mm, 70*mm))
        w, h = 100*mm, 70*mm
        c.setFillColorRGB(0.1, 0.1, 0.1)
        c.setFont("Helvetica-Bold", 10)
        c.drawCentredString(w/2, h - 12*mm, "ETIQUETA DE MOTOR")
        c.setFont("Helvetica", 6)
        c.setFillColorRGB(0.5, 0.5, 0.5)
        c.drawCentredString(w/2, h - 17*mm, datetime.now().strftime("%d/%m/%Y %H:%M"))
        motor = req.motor_text.strip()
        bc_val = motor  # la etiqueta siempre lleva el número de motor (fuente de verdad)
        c.setFont("Helvetica-Bold", 14)
        c.setFillColorRGB(0, 0, 0)
        c.drawCentredString(w/2, h - 28*mm, motor)
        try:
            code128_b = code128.Code128(bc_val, barHeight=12*mm, barWidth=0.3*mm)
            code128_b.drawOn(c, (w - code128_b.width) / 2, h - 48*mm)
        except Exception:
            rv = barcode.get_barcode_class("code128")
            rv_inst = rv(bc_val, writer=ImageWriter())
            bc_bytes = io.BytesIO()
            rv_inst.write(bc_bytes)
            bc_bytes.seek(0)
            c.drawImage(ImageReader(bc_bytes), (w - 80*mm) / 2, h - 50*mm, width=80*mm, height=14*mm)
        c.setFont("Courier", 5)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        c.drawCentredString(w/2, 4*mm, bc_val)
        c.showPage()
        c.save()
        pdf_bytes = buf.getvalue()
        buf.close()
        return Response(content=pdf_bytes, media_type="application/pdf",
                        headers={"Content-Disposition": f"attachment; filename=etiqueta_{motor.replace(' ', '_').replace('/', '_')}.pdf"})
    except ImportError as ie:
        log.warning(f"generate_label import error: {ie}")
        return {"success": False, "error": "Faltan librerias: reportlab o python-barcode"}
    except Exception as e:
        log.warning(f"generate_label error: {e}")
        return {"success": False, "error": str(e)}
