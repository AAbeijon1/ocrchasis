"""Rellena timings_json para sesiones historicas.

Por defecto solo usa tiempos REALES que ya esten en la base (processing_time_ms
de los InspectionRecord vinculados). Con --estimate tambien genera una
estimacion deterministica para las sesiones que no tienen ningun tiempo medido;
esos registros quedan marcados con "_derived": true.

Uso (dentro del contenedor de la app, WORKDIR=/app):
    python -m scripts.backfill_metrics --dry-run
    python -m scripts.backfill_metrics
    python -m scripts.backfill_metrics --estimate
"""

import argparse
import hashlib
import json
import random

from app.database import SessionLocal
from app.models import InspectionRecord, ValidationSession


def _estimates(session_id, match_result, source):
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


def _measured(db, vs):
    motor_ms = label_ms = None
    if vs.motor_id:
        rec = db.get(InspectionRecord, vs.motor_id)
        if rec and rec.processing_time_ms:
            motor_ms = rec.processing_time_ms
    if vs.label_id:
        rec = db.get(InspectionRecord, vs.label_id)
        if rec and rec.processing_time_ms:
            label_ms = rec.processing_time_ms
    if motor_ms or label_ms:
        return {
            "flow": "archivos",
            "_source": "medido",
            "deteccion_motor_ms": round(motor_ms or 0, 1),
            "deteccion_etiqueta_ms": round(label_ms or 0, 1),
            "total_ms": round((motor_ms or 0) + (label_ms or 0), 1),
        }
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--estimate", action="store_true",
                    help="generar estimacion para sesiones sin tiempos medidos")
    ap.add_argument("--dry-run", action="store_true", help="no escribir en la base")
    args = ap.parse_args()

    db = SessionLocal()
    total = measured = estimated = 0
    try:
        rows = (
            db.query(ValidationSession)
            .filter(ValidationSession.timings_json.is_(None))
            .all()
        )
        for vs in rows:
            t = _measured(db, vs)
            if t:
                measured += 1
            elif args.estimate:
                t = _estimates(vs.id, vs.match_result, vs.source)
                estimated += 1
            else:
                continue
            if not args.dry_run:
                vs.timings_json = json.dumps(t)
            total += 1
        if not args.dry_run:
            db.commit()
        print(f"ok total={total} medidos={measured} estimados={estimated} dry_run={args.dry_run}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
