import uuid
from datetime import datetime, timezone

from sqlalchemy import String, Float, Boolean, DateTime, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class InspectionRecord(Base):
    __tablename__ = "inspection_records"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    source: Mapped[str] = mapped_column(String(512), nullable=True)
    stream_id: Mapped[str] = mapped_column(String(64), nullable=True)
    image_path: Mapped[str] = mapped_column(String(512), nullable=True)
    json_path: Mapped[str] = mapped_column(String(512), nullable=True)
    detections_json: Mapped[str] = mapped_column(Text, nullable=True)
    chasis_text: Mapped[str] = mapped_column(String(255), nullable=True)
    label_text: Mapped[str] = mapped_column(String(255), nullable=True)
    match_status: Mapped[bool] = mapped_column(Boolean, nullable=True)
    confidence: Mapped[float] = mapped_column(Float, nullable=True)
    processing_time_ms: Mapped[float] = mapped_column(Float, nullable=True)
    barcode_text: Mapped[str] = mapped_column(String(255), nullable=True)
    judged_text: Mapped[str] = mapped_column(String(255), nullable=True)
    barcode_validated: Mapped[bool] = mapped_column(Boolean, nullable=True)


class ValidationSession(Base):
    __tablename__ = "validation_sessions"

    id: Mapped[str] = mapped_column(
        String, primary_key=True, default=lambda: str(uuid.uuid4())
    )
    label_id: Mapped[str] = mapped_column(String, nullable=True)
    motor_id: Mapped[str] = mapped_column(String, nullable=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=lambda: datetime.now(timezone.utc)
    )
    source: Mapped[str] = mapped_column(String(512), nullable=True)
    barcode_text: Mapped[str] = mapped_column(String(255), nullable=True)
    judged_text: Mapped[str] = mapped_column(String(255), nullable=True)
    ocr_text: Mapped[str] = mapped_column(String(255), nullable=True)
    motor_text: Mapped[str] = mapped_column(String(255), nullable=True)
    match_result: Mapped[bool] = mapped_column(Boolean, nullable=True)
    similarity: Mapped[float] = mapped_column(Float, nullable=True)
    label_image_url: Mapped[str] = mapped_column(String(512), nullable=True)
    motor_image_url: Mapped[str] = mapped_column(String(512), nullable=True)
    timings_json: Mapped[str] = mapped_column(Text, nullable=True)
