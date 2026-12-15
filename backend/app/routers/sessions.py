import uuid
import json
import logging
from difflib import SequenceMatcher

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import InspectionRecord, ValidationSession
from app.schemas import SaveSessionRequest, SessionReportResponse, SessionReportItem
from app.services.router_helpers import build_image_url

log = logging.getLogger("motor-inspection")
router = APIRouter(prefix="/api/v1", tags=["inspection"])


@router.post("/session/save")
def save_session(req: SaveSessionRequest, db: Session = Depends(get_db)):
    try:
        # El servidor es la autoridad: recalcula la igualdad exacta motor==etiqueta
        # (y motor==código de barras si hay barcode), sin confiar en el cliente.
        from app.services.match_service import compute_match
        motor = (req.motor_text or "").strip()
        label = (req.ocr_text or req.judged_text or "").strip()
        barcode = (req.barcode_text or "").strip()
        label_res = compute_match(motor, label)
        barcode_res = compute_match(motor, barcode)
        checks = [r["match"] for r in (label_res, barcode_res) if r["match"] is not None]
        match_result = bool(all(checks)) if checks else None
        similarity = (
            label_res["similarity"]
            if label_res["match"] is not None
            else barcode_res["similarity"]
        )
        session = ValidationSession(
            id=str(uuid.uuid4()), label_id=req.label_id, motor_id=req.motor_id,
            source=req.source, barcode_text=req.barcode_text, judged_text=req.judged_text,
            ocr_text=req.ocr_text, motor_text=req.motor_text,
            match_result=match_result, similarity=similarity,
            label_image_url=req.label_image_url, motor_image_url=req.motor_image_url,
            timings_json=json.dumps(req.timings) if req.timings else None,
        )
        db.add(session)
        db.commit()
        return {"success": True, "session_id": session.id}
    except Exception as e:
        log.warning(f"Save session failed: {e}")
        return {"success": False, "error": str(e)}


@router.get("/sessions/report", response_model=SessionReportResponse)
def get_sessions_report(
    db: Session = Depends(get_db),
    match: str = Query("all", regex="^(all|ok|ng)$"),
):
    try:
        # Query ValidationSessions for match data
        all_vs = db.query(ValidationSession).all()
        vs_by_id = {}
        for vs in all_vs:
            if vs.label_id:
                vs_by_id[vs.label_id] = vs
            if vs.motor_id:
                vs_by_id[vs.motor_id] = vs

        records = (
            db.query(InspectionRecord)
            .order_by(InspectionRecord.timestamp.desc())
            .limit(200)
            .all()
        )
        sources = {}
        for r in records:
            raw = []
            if r.detections_json:
                raw = json.loads(r.detections_json)
            dets = get_items_detections(raw)
            has_nmotor = any(d.get("class_name") == "nmotor" for d in dets if isinstance(d, dict))
            has_netiqueta = any(d.get("class_name") == "netiqueta" for d in dets if isinstance(d, dict))
            is_label = has_netiqueta or bool(r.barcode_text or r.label_text)
            is_motor = has_nmotor or bool(r.chasis_text)
            src = r.source or r.id
            if src not in sources:
                sources[src] = {"label": None, "motor": None}
            entry = {
                "id": r.id, "timestamp": r.timestamp, "source": r.source,
                "barcode_text": r.barcode_text, "judged_text": r.judged_text,
                "ocr_text": r.label_text or "", "motor_text": r.chasis_text or "",
                "match_result": r.match_status,
                "image_url": build_image_url(r.image_path),
            }
            if is_label and is_motor:
                if sources[src]["label"] is None or r.barcode_text:
                    sources[src]["label"] = entry
                if sources[src]["motor"] is None:
                    sources[src]["motor"] = entry
            elif is_label:
                if sources[src]["label"] is None or r.barcode_text:
                    sources[src]["label"] = entry
            elif is_motor:
                if sources[src]["motor"] is None:
                    sources[src]["motor"] = entry
            else:
                if sources[src]["label"] is None:
                    sources[src]["label"] = entry
        items = []
        for src, pair in sources.items():
            label = pair["label"]
            motor = pair["motor"]
            label_text = (label or {}).get("ocr_text", "")
            motor_text = (motor or {}).get("motor_text", "")
            row_id = (label or motor)["id"]

            match_result = None
            similarity = None

            # 1. Try ValidationSession by either label_id or motor_id
            for item_id in [(label or {}).get("id"), (motor or {}).get("id")]:
                if not item_id:
                    continue
                vs = vs_by_id.get(item_id)
                if vs is not None and vs.match_result is not None:
                    match_result = vs.match_result
                    similarity = vs.similarity
                    break

            # 2. Fallback: compute from OCR text (works when label+motor records are paired)
            if match_result is None and label_text and motor_text:
                label_number = label_text or (label or {}).get("judged_text") or (label or {}).get("barcode_text")
                from app.services.match_service import compute_match
                res = compute_match(motor_text, label_number)
                match_result = res["match"]
                similarity = res["similarity"]

            # 3. Fallback: use InspectionRecord.match_status from either entry
            if match_result is None:
                for entry in [label, motor]:
                    if entry and entry.get("match_result") is not None:
                        match_result = entry["match_result"]
                        break

            items.append(SessionReportItem(
                id=row_id, timestamp=(label or motor)["timestamp"], source=src,
                barcode_text=(label or {}).get("barcode_text"),
                judged_text=(label or {}).get("judged_text"),
                ocr_text=label_text, motor_text=motor_text,
                match_result=match_result, similarity=similarity,
                label_image_url=(label or {}).get("image_url"),
                motor_image_url=(motor or {}).get("image_url"),
            ))
        try:
            link_label_to_motor = {}
            link_motor_to_label = {}
            for vs in all_vs:
                if vs.label_id and vs.motor_image_url:
                    link_label_to_motor[vs.label_id] = vs.motor_image_url
                if vs.motor_id and vs.label_image_url:
                    link_motor_to_label[vs.motor_id] = vs.label_image_url
            for item in items:
                if not item.motor_image_url and item.id in link_label_to_motor:
                    item.matched_motor_image_url = link_label_to_motor[item.id]
                if not item.label_image_url and item.id in link_motor_to_label:
                    item.matched_label_image_url = link_motor_to_label[item.id]
        except Exception as link_e:
            log.warning(f"Casamiento lookup failed: {link_e}")

        # Filter by match status
        if match == "ok":
            items = [it for it in items if it.match_result is True]
        elif match == "ng":
            items = [it for it in items if it.match_result is False]

        return SessionReportResponse(success=True, sessions=items)
    except Exception as e:
        log.warning(f"Sessions report query failed: {e}")
        return SessionReportResponse(success=False, sessions=[])


def get_items_detections(raw):
    if raw and isinstance(raw[0], dict) and "class_name" in raw[0]:
        return raw
    dets = []
    for f in raw:
        dets.extend(f.get("detections") or [])
    return dets
