from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException

from app.schemas import (
    InspectionResponse, InspectionResult, StreamStartRequest,
    StreamInfo, StreamListResponse,
)
from app.services.video_processor import start_stream, stop_stream, get_stream, list_streams

router = APIRouter(prefix="/api/v1", tags=["inspection"])


@router.post("/stream/start", response_model=InspectionResponse)
def start_stream_endpoint(req: StreamStartRequest):
    stream_id = start_stream(req.source, req.interval)
    return InspectionResponse(
        success=True,
        data=InspectionResult(
            id=stream_id, timestamp=datetime.now(timezone.utc), source=req.source, stream_id=stream_id,
        ),
    )


@router.post("/stream/{stream_id}/stop", response_model=InspectionResponse)
def stop_stream_endpoint(stream_id: str):
    ok = stop_stream(stream_id)
    if not ok:
        raise HTTPException(404, "Stream not found")
    return InspectionResponse(success=True)


@router.get("/stream/{stream_id}/latest", response_model=InspectionResponse)
def get_latest_result(stream_id: str):
    stream = get_stream(stream_id)
    if not stream:
        raise HTTPException(404, "Stream not found")
    return InspectionResponse(success=True, data=stream.get("latest"))


@router.get("/streams", response_model=StreamListResponse)
def list_active_streams():
    streams = list_streams()
    info_list = [
        StreamInfo(
            stream_id=s["stream_id"], source=s["source"], status=s["status"],
            started_at=s["started_at"], latest_result=s.get("latest"),
        )
        for s in streams
    ]
    return StreamListResponse(success=True, streams=info_list)
