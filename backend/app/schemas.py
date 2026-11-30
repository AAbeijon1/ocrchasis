from pydantic import BaseModel, Field
from datetime import datetime


class BoundingBox(BaseModel):
    x1: int
    y1: int
    x2: int
    y2: int
    label: str
    confidence: float


class DetectionResult(BaseModel):
    class_name: str
    bbox: BoundingBox
    ocr_text: str | None = None


class InspectionResult(BaseModel):
    id: str
    timestamp: datetime
    source: str | None = None
    stream_id: str | None = None
    image_url: str | None = None
    json_url: str | None = None
    detections: list[DetectionResult] = []
    chasis_text: str | None = None
    label_text: str | None = None
    match_status: bool | None = None
    confidence: float | None = None
    processing_time_ms: float | None = None


class InspectionResponse(BaseModel):
    success: bool
    data: InspectionResult | None = None
    error: str | None = None


class StreamStartRequest(BaseModel):
    source: str
    interval: float | None = None


class StreamInfo(BaseModel):
    stream_id: str
    source: str
    status: str
    started_at: datetime
    latest_result: InspectionResult | None = None


class StreamListResponse(BaseModel):
    success: bool
    streams: list[StreamInfo] = []


class ProcessedFrame(BaseModel):
    frame_number: int
    image_url: str
    detections: list[DetectionResult]
    ocr_text: str | None = None
    is_motor: bool | None = None
    match_info: dict | None = None


class ProcessVideoResponse(BaseModel):
    success: bool
    video_name: str
    total_frames: int
    frames_saved: int
    output_dir: str
    frames: list[ProcessedFrame]
    error: str | None = None


class AsyncProcessStartResponse(BaseModel):
    success: bool
    process_id: str
    video_name: str
    total_frames: int


class ValidateRequest(BaseModel):
    text: str
    class_: str = Field(default="nmotor", alias="class")
    threshold: float = 0.9


class AsyncProcessPollResponse(BaseModel):
    success: bool
    process_id: str
    done: bool
    total_frames: int
    frames_processed: int
    frames_saved: int
    output_dir: str | None = None
    frames: list[ProcessedFrame]
    error: str | None = None
    video_name: str | None = None


class LabelInspectResult(BaseModel):
    id: str
    barcode_text: str | None = None
    ocr_text: str | None = None
    judged_text: str | None = None
    barcode_validated: bool = False
    image_url: str | None = None
    detections: list[DetectionResult] = []


class LabelInspectResponse(BaseModel):
    success: bool
    data: LabelInspectResult | None = None
    error: str | None = None


class SaveSessionRequest(BaseModel):
    label_id: str
    motor_id: str
    source: str | None = None
    barcode_text: str | None = None
    judged_text: str | None = None
    ocr_text: str | None = None
    motor_text: str | None = None
    match_result: bool | None = None
    similarity: float | None = None
    label_image_url: str | None = None
    motor_image_url: str | None = None
    timings: dict | None = None


class SessionReportItem(BaseModel):
    id: str
    timestamp: datetime | None = None
    source: str | None = None
    barcode_text: str | None = None
    judged_text: str | None = None
    ocr_text: str | None = None
    motor_text: str | None = None
    match_result: bool | None = None
    similarity: float | None = None
    label_image_url: str | None = None
    motor_image_url: str | None = None
    matched_label_image_url: str | None = None
    matched_motor_image_url: str | None = None


class SessionReportResponse(BaseModel):
    success: bool
    sessions: list[SessionReportItem] = []


class LabelPrintRequest(BaseModel):
    motor_text: str
    barcode_text: str | None = None
