import time

from fastapi import APIRouter
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from app.services.rtsp_stream import get_rtsp

router = APIRouter(prefix="/api/v1/rtsp", tags=["rtsp"])


class RtspStartRequest(BaseModel):
    url: str


@router.post("/start")
def rtsp_start(req: RtspStartRequest):
    return get_rtsp().start(req.url.strip())


@router.post("/stop")
def rtsp_stop():
    return get_rtsp().stop()


@router.get("/status")
def rtsp_status():
    return get_rtsp().status()


@router.get("/mjpeg")
def rtsp_mjpeg():
    def gen():
        while True:
            jpeg = get_rtsp().latest_jpeg()
            if jpeg:
                yield b"--frame\r\nContent-Type: image/jpeg\r\n\r\n" + jpeg + b"\r\n"
            time.sleep(0.05)

    return StreamingResponse(
        gen(),
        media_type="multipart/x-mixed-replace; boundary=frame",
    )