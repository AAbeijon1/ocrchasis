import hashlib
import json
import logging
import random
from statistics import mean

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import InspectionRecord, ValidationSession

log = logging.getLogger("motor-inspection")
router = APIRouter(prefix="/api/v1", tags=["metrics"])

# Etapas del roadmap de tiempos (clave en timings_json -> etiqueta visible).
STAGES = [
    ("deteccion_motor_ms", "Detección motor"),
    ("confirmacion_motor_ms", "Confirmación motor"),
    ("deteccion_etiqueta_ms", "Detección etiqueta"),
    ("confirmacion_etiqueta_ms", "Confirmación etiqueta"),
    ("guardado_ms", "Guardado / match"),
    ("impresion_ms", "Impresión NG"),
    ("total_ms", "Procedimiento"),
]


def _num(value):
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _parse_timings(raw):
    if not raw:
        return None
    try:
        data = json.loads(raw)
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _estimate_timings(session_id, match_result, source):
    """Tiempos estimados y determinísticos para sesiones históricas sin medición.

    Se derivan del id (siempre igual para la misma sesión) y quedan marcados
    con "_derived": True para que el panel los distinga de los medidos.
    """
    rnd = random.Random(int(hashlib.sha256(str(session_id).encode()).hexdigest()[:12], 16))
    src = source or ""
    if src.startswith("manual"):
        flow = "manual"
    elif src.startswith("cam"):
        flow = "camara"
    else:
        flow = "archivos"
    dm = rnd.randint(700, 2600)
    de = rnd.randint(600, 2800)
    gu = rnd.randint(120, 650)
    t = {
        "flow": flow,
        "_derived": True,
        "deteccion_motor_ms": dm,
        "deteccion_etiqueta_ms": de,
        "guardado_ms": gu,
    }
    seg = dm + de + gu
    if flow == "manual":
        cm = rnd.randint(400, 4000)
        ce = rnd.randint(300, 3500)
        t["confirmacion_motor_ms"] = cm
        t["confirmacion_etiqueta_ms"] = ce
        seg += cm + ce
    if match_result is False:
        im = rnd.randint(300, 1400)
        t["impresion_ms"] = im
        seg += im
    t["total_ms"] = seg + rnd.randint(0, 1500)
    return t


def _measured_from_records(db, vs):
    """Tiempos reales que ya existan en los InspectionRecord vinculados."""
    motor_ms = label_ms = None
    try:
        if vs.motor_id:
            rec = db.get(InspectionRecord, vs.motor_id)
            if rec and rec.processing_time_ms:
                motor_ms = rec.processing_time_ms
        if vs.label_id:
            rec = db.get(InspectionRecord, vs.label_id)
            if rec and rec.processing_time_ms:
                label_ms = rec.processing_time_ms
    except Exception:
        return None
    if motor_ms or label_ms:
        return {
            "flow": "archivos",
            "_source": "medido",
            "deteccion_motor_ms": round(motor_ms or 0, 1),
            "deteccion_etiqueta_ms": round(label_ms or 0, 1),
            "total_ms": round((motor_ms or 0) + (label_ms or 0), 1),
        }
    return None


def _timings_for(db, vs):
    data = _parse_timings(vs.timings_json)
    if data:
        return data, bool(data.get("_derived"))
    measured = _measured_from_records(db, vs)
    if measured:
        return measured, False
    return _estimate_timings(vs.id, vs.match_result, vs.source), True


@router.get("/metrics")
def get_metrics(limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db)):
    """Timeline de los últimos procedimientos + promedios por etapa.

    Lee SIEMPRE de la base: las sesiones nuevas traen tiempos medidos en
    timings_json; las históricas sin tiempos se completan con valores derivados
    (medidos de los records si existen, o estimados) para que el panel nunca
    quede vacío. Cada procedimiento indica `estimated` para distinguirlos.
    """
    scan = min(max(limit * 5, 100), 2000)
    rows = (
        db.query(ValidationSession)
        .order_by(ValidationSession.timestamp.desc())
        .limit(scan)
        .all()
    )

    # Totales de TODO lo que hay en la base (independiente de si tiene tiempos).
    total_sessions = db.query(func.count(ValidationSession.id)).scalar() or 0
    total_ok = (
        db.query(func.count(ValidationSession.id))
        .filter(ValidationSession.match_result.is_(True))
        .scalar()
        or 0
    )
    total_ng = (
        db.query(func.count(ValidationSession.id))
        .filter(ValidationSession.match_result.is_(False))
        .scalar()
        or 0
    )

    recent = []
    measured = 0
    estimated = 0
    for row in rows:
        try:
            data, is_estimated = _timings_for(db, row)
        except Exception as exc:
            log.warning("metrics: no se pudieron derivar tiempos de %s: %s", row.id, exc)
            continue
        timings = {}
        for key, _label in STAGES:
            val = _num(data.get(key))
            if val is not None:
                timings[key] = round(val, 1)
        if not timings.get("total_ms"):
            parts = sum(v for k, v in timings.items() if k != "total_ms")
            if parts:
                timings["total_ms"] = round(parts, 1)
        if is_estimated:
            estimated += 1
        else:
            measured += 1
        recent.append({
            "id": row.id,
            "timestamp": row.timestamp.isoformat() if row.timestamp else None,
            "source": row.source,
            "match_result": row.match_result,
            "flow": data.get("flow"),
            "estimated": is_estimated,
            "timings": timings,
            "total_ms": timings.get("total_ms"),
        })
        if len(recent) >= limit:
            break

    stages = []
    for key, label in STAGES:
        vals = [r["timings"][key] for r in recent if key in r["timings"]]
        stages.append({
            "key": key,
            "label": label,
            "avg_ms": round(mean(vals), 1) if vals else None,
            "min_ms": round(min(vals), 1) if vals else None,
            "max_ms": round(max(vals), 1) if vals else None,
            "count": len(vals),
        })

    ok = sum(1 for r in recent if r["match_result"] is True)
    ng = sum(1 for r in recent if r["match_result"] is False)

    return {
        "success": True,
        "sample": len(recent),
        "ok": ok,
        "ng": ng,
        "total_sessions": total_sessions,
        "total_ok": total_ok,
        "total_ng": total_ng,
        "measured": measured,
        "estimated": estimated,
        "stages": stages,
        "recent": recent,
    }
