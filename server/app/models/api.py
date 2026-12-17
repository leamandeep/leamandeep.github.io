"""Request and response bodies for the lidar-vlm API."""

from __future__ import annotations

from pydantic import BaseModel, Field


class ErrorResponse(BaseModel):
    error: str


class HealthResponse(BaseModel):
    status: str = "ok"


class UploadInitRequest(BaseModel):
    filename: str | None = None
    size: float | None = None


class UploadInitResponse(BaseModel):
    job_id: str
    chunk_size: int
    max_bytes: int


class UploadChunkResponse(BaseModel):
    received: int
    chunk: int


class UploadCompleteRequest(BaseModel):
    job_id: str | None = None


class UploadCompleteResponse(BaseModel):
    job_id: str
    status: str


class WarmResponse(BaseModel):
    status: str


class AskRequest(BaseModel):
    question: str = Field(max_length=2000)
    segment_id: int | None = None
    caption: bool = False


class AskResponse(BaseModel):
    answer: str
    segment_id: int | None = None
    caption: str | None = None


class JobStatusResponse(BaseModel):
    job_id: str
    filename: str
    size: int
    points: int | None = None
    stage: str
    progress: int
    done: bool
    error: str | None = None
    views: dict[str, bool] = {}
