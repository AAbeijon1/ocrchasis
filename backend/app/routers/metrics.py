import json
import logging
from statistics import mean

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import ValidationSession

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


@router.get("/metrics")
def get_metrics(limit: int = Query(50, ge=1, le=500), db: Session = Depends(get_db)):
    """Timeline de los últimos procedimientos + promedios por etapa.

    Solo considera ValidationSession con timings_json (sesiones medidas desde
    que se agregó la instrumentación). `limit` es la cantidad de procedimientos
    con tiempos que se devuelven; se escanea más historial para encontrarlos.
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
    for row in rows:
        data = _parse_timings(row.timings_json)
        if not data:
            continue
        timings = {}
        for key, _label in STAGES:
            val = _num(data.get(key))
            if val is not None:
                timings[key] = round(val, 1)
        recent.append({
            "id": row.id,
            "timestamp": row.timestamp.isoformat() if row.timestamp else None,
            "source": row.source,
            "match_result": row.match_result,
            "flow": data.get("flow"),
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
        "stages": stages,
        "recent": recent,
    }
