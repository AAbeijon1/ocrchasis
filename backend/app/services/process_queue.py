import json
import logging
import queue
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from difflib import SequenceMatcher
from pathlib import Path

from app.database import SessionLocal
from app.models import InspectionRecord
from app.schemas import ProcessedFrame
from app.services.router_helpers import build_image_url, get_detections, compute_match_info, process_window
from app.config import OUTPUT_DIR

log = logging.getLogger("motor-inspection")

PROCESS_QUEUE: queue.Queue = queue.Queue()
_active_processes: dict[str, dict] = {}
_process_lock = threading.Lock()
_QUEUE_WORKER_STARTED = False


def start_queue_worker():
    global _QUEUE_WORKER_STARTED
    if _QUEUE_WORKER_STARTED:
        return
    _QUEUE_WORKER_STARTED = True

    def _loop():
        log.info("Queue worker started")
        while True:
            try:
                item = PROCESS_QUEUE.get()
                log.info(f"Queue got item: {item[0] if item else None}")
                if item is None:
                    break
                pid, vpath, out, fname, is_img = item
                _process_worker(pid, vpath, out, fname, is_img)
                log.info(f"Queue finished: {pid}")
            except Exception as e:
                log.error(f"Queue error: {e}", exc_info=True)

    t = threading.Thread(target=_loop, daemon=True)
    t.start()


def _process_worker(process_id: str, video_path: str, out_dir: Path, filename: str, is_image: bool):
    start = time.perf_counter()
    log.info(f"Worker {process_id} started: {filename}")
    try:
        worker_script = Path(__file__).resolve().parent.parent / "process_worker.py"
        cmd = [
            sys.executable, str(worker_script),
            "--video_path", video_path,
            "--out_dir", str(out_dir),
            "--filename", filename,
            "--is_image", str(is_image),
        ]
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
        try:
            output = json.loads(result.stdout) if result.stdout.strip() else {}
        except json.JSONDecodeError:
            log.error(f"Worker stdout (len={len(result.stdout)}): {result.stdout[:300]}")
            log.error(f"Worker stderr: {result.stderr[:500]}")
            raise ValueError(f"Invalid JSON from worker: {result.stdout[:200]}")
        if output.get("error"):
            raise ValueError(f"Worker error: {output['error']}")
        if result.returncode != 0:
            raise ValueError(f"Worker failed (rc={result.returncode}):\n{result.stderr[:500]}")
        frames_data = output.get("frames", [])
        saved_count = output.get("frames_saved", 0)
        elapsed = round((time.perf_counter() - start) * 1000, 1)
        log.info(f"Worker {process_id} done in {elapsed}ms, frames_saved={saved_count}")

        with _process_lock:
            if process_id in _active_processes:
                info = _active_processes[process_id]
                info["done"] = True
                info["frames_processed"] = output.get("total_frames", 0)
                info["frames_saved"] = saved_count
                for fdata in frames_data:
                    f = ProcessedFrame(**fdata)
                    info["frames"].append(f)
                result_data = {
                    "id": process_id,
                    "source": filename,
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "total_frames": output.get("total_frames", 0),
                    "frames_saved": saved_count,
                    "output_dir": f"/outputs/{out_dir.name}",
                    "frames": [f.model_dump() for f in info["frames"]],
                }
                with open(out_dir / "result.json", "w", encoding="utf-8") as f:
                    json.dump(result_data, f, indent=2, ensure_ascii=False)

                try:
                    chasis_text = None
                    label_text = None
                    confidence = None
                    for fdata in result_data.get("frames") or []:
                        for d in fdata.get("detections") or []:
                            if d.get("class_name") == "nmotor" and d.get("ocr_text"):
                                chasis_text = d["ocr_text"]
                            if d.get("class_name") == "netiqueta" and d.get("ocr_text"):
                                label_text = d["ocr_text"]
                            bbox = d.get("bbox") or {}
                            conf = bbox.get("confidence")
                            if conf is not None and (confidence is None or conf > confidence):
                                confidence = conf
                    match_status = None
                    if chasis_text and label_text:
                        _a = chasis_text.replace(" ", "").replace("\t", "")
                        _b = label_text.replace(" ", "").replace("\t", "")
                        match_status = SequenceMatcher(None, _a, _b).ratio() >= 0.85
                    sdb = SessionLocal()
                    record = InspectionRecord(
                        id=process_id,
                        source=filename,
                        image_path=str(out_dir / "frame_0000.jpg") if saved_count else None,
                        json_path=str(out_dir / "result.json"),
                        detections_json=json.dumps(result_data.get("frames", [])),
                        chasis_text=chasis_text,
                        label_text=label_text,
                        match_status=match_status,
                        confidence=confidence,
                        processing_time_ms=elapsed,
                    )
                    sdb.add(record)
                    sdb.commit()
                    sdb.close()
                except Exception as dbe:
                    log.warning(f"DB save in worker skipped: {dbe}")

    except Exception as e:
        log.error(f"Worker {process_id} error: {e}", exc_info=True)
        with _process_lock:
            if process_id in _active_processes:
                _active_processes[process_id]["error"] = str(e)
                _active_processes[process_id]["done"] = True


def get_active_process(process_id: str):
    with _process_lock:
        return _active_processes.get(process_id)


def create_process_info(process_id: str, out_dir_name: str, filename: str, total: int):
    info = {
        "process_id": process_id,
        "status": "starting",
        "done": False,
        "error": None,
        "total_frames": 0,
        "frames_processed": 0,
        "frames_saved": 0,
        "frames": [],
        "output_dir": f"/outputs/{out_dir_name}",
        "video_name": filename,
    }
    with _process_lock:
        _active_processes[process_id] = info
    return info
