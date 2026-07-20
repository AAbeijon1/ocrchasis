import uuid
import os
import logging
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, UploadFile, File, HTTPException

from app.schemas import AsyncProcessStartResponse, AsyncProcessPollResponse
from app.config import UPLOAD_DIR, OUTPUT_DIR
from app.services.process_queue import (
    PROCESS_QUEUE, start_queue_worker, get_active_process, create_process_info,
)
from app.services.router_helpers import IMAGE_EXTENSIONS

log = logging.getLogger("motor-inspection")
router = APIRouter(prefix="/api/v1", tags=["inspection"])


@router.post("/process-video", response_model=AsyncProcessStartResponse)
async def process_video_endpoint(file: UploadFile = File(...)):
    video_bytes = await file.read()
    if not video_bytes:
        raise HTTPException(400, "Empty file")
    process_id = str(uuid.uuid4())[:8]
    stem = Path(file.filename or "video.mp4").stem
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    out_dir = Path(OUTPUT_DIR) / f"{stem}_{ts}"
    out_dir.mkdir(parents=True, exist_ok=True)
    file_ext = Path(file.filename or "file.jpg").suffix.lower()
    is_image = file_ext in IMAGE_EXTENSIONS
    video_path = os.path.join(UPLOAD_DIR, f"{process_id}{file_ext}")
    os.makedirs(UPLOAD_DIR, exist_ok=True)
    with open(video_path, "wb") as f:
        f.write(video_bytes)
    total = 1 if is_image else 0
    info = create_process_info(process_id, out_dir.name, file.filename or "unknown", total)
    PROCESS_QUEUE.put((process_id, video_path, out_dir, file.filename or "unknown", is_image))
    start_queue_worker()
    return AsyncProcessStartResponse(
        success=True, process_id=process_id,
        video_name=file.filename or "video.mp4", total_frames=total,
    )


@router.get("/process/{process_id}/poll", response_model=AsyncProcessPollResponse)
def poll_process(process_id: str):
    info = get_active_process(process_id)
    if not info:
        raise HTTPException(404, "Process not found")
    return AsyncProcessPollResponse(
        success=True, process_id=process_id, done=info["done"],
        total_frames=info["total_frames"], frames_processed=info["frames_processed"],
        frames_saved=info["frames_saved"], output_dir=info.get("output_dir"),
        frames=info["frames"], error=info.get("error"), video_name=info.get("video_name"),
    )
