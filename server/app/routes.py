"""HTTP routes. Paths and bodies match the browser client exactly."""

from __future__ import annotations

import math
import re

import numpy as np
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse
from PIL import Image

from .config import settings
from .meta import TileMeta, extract_tile_meta
from .models import (
    AskRequest,
    AskResponse,
    ErrorResponse,
    HealthResponse,
    JobStatusResponse,
    UploadChunkResponse,
    UploadCompleteRequest,
    UploadCompleteResponse,
    UploadInitRequest,
    UploadInitResponse,
    WarmResponse,
)
from .polygon import segment_mask_from_laz
from .prompt import build_prompt
from .render import render_resolution
from .runtime import runtime
from .store import (
    VIEWS,
    available_views,
    chunk_path,
    create_job,
    finish_upload,
    get_job,
    is_las_name,
    view_path,
)

router = APIRouter()

CAPTION_INTENT = re.compile(r"describe|caption|looks? like|what.*in this (scene|tile|image)", re.I)

_meta_cache: dict[str, TileMeta] = {}


def _status(job) -> JobStatusResponse:
    return JobStatusResponse(
        job_id=job.id,
        filename=job.filename,
        size=job.size,
        points=job.points,
        stage="done" if job.done else job.stage,
        progress=job.progress,
        done=job.done,
        error=job.error,
        views=available_views(job),
    )


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse()


@router.post(
    "/upload/init",
    status_code=201,
    response_model=UploadInitResponse,
    responses={400: {"model": ErrorResponse}, 413: {"model": ErrorResponse}},
)
async def upload_init(payload: UploadInitRequest) -> UploadInitResponse:
    filename = payload.filename or ""
    size = payload.size

    if not is_las_name(filename):
        raise HTTPException(status_code=400, detail="only LAS or LAZ files are accepted")
    if size is None or not math.isfinite(size) or size <= 0:
        raise HTTPException(status_code=400, detail="missing or invalid file size")
    if size > settings.max_bytes:
        raise HTTPException(
            status_code=413,
            detail=(
                f"file is larger than {settings.max_upload_mb:g} MB "
                f"({int(size)} bytes)"
            ),
        )

    job = create_job(filename, int(size))
    return UploadInitResponse(
        job_id=job.id,
        chunk_size=settings.chunk_bytes,
        max_bytes=settings.max_bytes,
    )


@router.post(
    "/upload/chunk/{job_id}/{index}",
    response_model=UploadChunkResponse,
    responses={
        400: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        413: {"model": ErrorResponse},
    },
)
async def upload_chunk(job_id: str, index: int, request: Request) -> UploadChunkResponse:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job")
    if job.done:
        raise HTTPException(status_code=409, detail="job already complete")
    if index < 0 or index >= job.expected_chunks:
        raise HTTPException(status_code=400, detail="chunk index out of range")

    target = chunk_path(job, index)
    limit = settings.chunk_bytes + 1024
    received = 0

    with target.open("wb") as output:
        async for piece in request.stream():
            received += len(piece)
            if received > limit:
                output.close()
                target.unlink(missing_ok=True)
                raise HTTPException(
                    status_code=413,
                    detail="chunk is larger than the advertised chunk size",
                )
            output.write(piece)

    job.chunks[index] = received
    return UploadChunkResponse(received=job.received, chunk=index)


@router.post(
    "/upload/complete",
    response_model=UploadCompleteResponse,
    responses={400: {"model": ErrorResponse}, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
async def upload_complete(payload: UploadCompleteRequest) -> UploadCompleteResponse:
    job = get_job(payload.job_id or "")
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job")
    if job.done:
        raise HTTPException(status_code=409, detail="job already complete")

    for index in range(job.expected_chunks):
        if index not in job.chunks:
            raise HTTPException(status_code=400, detail=f"missing chunk {index}")

    if job.received != job.size:
        raise HTTPException(
            status_code=400,
            detail=f"size mismatch: expected {job.size}, received {job.received}",
        )

    try:
        await finish_upload(job)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error

    return UploadCompleteResponse(job_id=job.id, status="queued")


@router.get(
    "/jobs/{job_id}",
    response_model=JobStatusResponse,
    responses={404: {"model": ErrorResponse}},
)
async def job_status(job_id: str) -> JobStatusResponse:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job")
    return _status(job)


@router.get("/jobs/{job_id}/views/{view}.bin", responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}})
async def job_view_bin(job_id: str, view: str) -> FileResponse:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job")
    if view not in VIEWS:
        raise HTTPException(status_code=404, detail="unknown view")
    path = view_path(job, view, "bin")
    if not path.exists():
        raise HTTPException(status_code=409, detail=f"{view} view not ready yet")
    return FileResponse(path, media_type="application/octet-stream")


@router.get("/jobs/{job_id}/views/{view}.json", responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}})
async def job_view_meta(job_id: str, view: str) -> FileResponse:
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job")
    if view not in VIEWS:
        raise HTTPException(status_code=404, detail="unknown view")
    path = view_path(job, view, "json")
    if not path.exists():
        raise HTTPException(status_code=409, detail=f"{view} view not ready yet")
    return FileResponse(path, media_type="application/json")


def _ready_job(job_id: str):
    job = get_job(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job")
    if not job.done:
        raise HTTPException(status_code=409, detail="job not ready yet")
    if runtime.sam_active:
        raise HTTPException(status_code=409, detail="model busy")
    return job


def _tile_meta(job) -> TileMeta:
    with runtime.lock:
        if job.id not in _meta_cache:
            _meta_cache[job.id] = extract_tile_meta(job.dir / "segmented.las")
        return _meta_cache[job.id]


def _segment_mask(job, image: np.ndarray, segment_id: int) -> np.ndarray:
    """Segment pixel mask in render.png geometry.

    render.png is produced by ``render_laz`` at ``render_resolution(extent)``
    over the full segmented LAZ; using that same shared resolution (not a
    width-derived guess) makes the mask shape and placement match the image.
    """
    import laspy

    path = job.dir / "segmented.las"
    with laspy.open(str(path)) as reader:
        mins = np.asarray(reader.header.mins, dtype=float)
        maxs = np.asarray(reader.header.maxs, dtype=float)
    extent = maxs[:2] - mins[:2]
    resolution = render_resolution((float(extent[0]), float(extent[1])))
    return segment_mask_from_laz(path, segment_id, resolution=resolution)


@router.post(
    "/jobs/{job_id}/chat/warm",
    response_model=WarmResponse,
    responses={404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
def chat_warm(job_id: str) -> WarmResponse:
    _ready_job(job_id)
    with runtime.lock:
        if runtime.sam_active:
            raise HTTPException(status_code=409, detail="model busy")
        runtime.ensure_flan()
    return WarmResponse(status="ready")


@router.post(
    "/jobs/{job_id}/ask",
    response_model=AskResponse,
    responses={
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
    },
)
def ask(job_id: str, payload: AskRequest) -> AskResponse:
    job = _ready_job(job_id)
    if not payload.question.strip():
        raise HTTPException(status_code=422, detail="question must not be empty")
    meta = _tile_meta(job)
    if payload.segment_id is not None and payload.segment_id not in {
        seg.segment_id for seg in meta.segments
    }:
        raise HTTPException(status_code=422, detail="unknown segment")

    want_caption = payload.caption or bool(CAPTION_INTENT.search(payload.question))
    caption: str | None = None
    with runtime.lock:
        if runtime.sam_active:
            raise HTTPException(status_code=409, detail="model busy")
        if want_caption:
            blip = runtime.ensure_blip()
            try:
                image = np.asarray(Image.open(job.dir / "render.png").convert("RGB"))
                mask = (
                    _segment_mask(job, image, payload.segment_id)
                    if payload.segment_id is not None
                    else None
                )
                caption = blip.caption(image, mask)
            finally:
                runtime.release_blip()
        flan = runtime.ensure_flan()
        prompt = build_prompt(meta, payload.question, segment_id=payload.segment_id)
        answer = flan.answer(prompt, caption)
    return AskResponse(answer=answer, segment_id=payload.segment_id, caption=caption)
