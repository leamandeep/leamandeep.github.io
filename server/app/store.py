"""Job store plus chunk assembly. Storage is ephemeral by design."""

from __future__ import annotations

import asyncio
import threading
import uuid
from pathlib import Path

from .config import settings
from .las import MAGIC, read_magic, read_point_count
from .models import Job
from .pipeline import run_pipeline

JOBS: dict[str, Job] = {}
VIEWS = ("preview", "ground", "segment")

# One pipeline at a time: two 2M-point pipelines can OOM a 16GB Space.
_pipeline_gate = threading.Semaphore(1)


def is_las_name(name: str) -> bool:
    return name.lower().endswith((".las", ".laz"))


def get_job(job_id: str) -> Job | None:
    return JOBS.get(job_id)


def create_job(filename: str, size: int) -> Job:
    job_id = str(uuid.uuid4())
    job_dir = settings.data_dir / job_id
    job_dir.mkdir(parents=True, exist_ok=True)

    job = Job(
        id=job_id,
        filename=filename,
        size=size,
        dir=job_dir,
        expected_chunks=max(1, -(-size // settings.chunk_bytes)),
    )
    JOBS[job_id] = job
    return job


def chunk_path(job: Job, index: int) -> Path:
    return job.dir / f"chunk-{index}"


def assemble(job: Job) -> Path:
    target = job.dir / job.asset_name
    with target.open("wb") as output:
        for index in range(job.expected_chunks):
            output.write(chunk_path(job, index).read_bytes())
    return target


def remove_chunk_files(job: Job) -> None:
    for index in range(job.expected_chunks):
        chunk_path(job, index).unlink(missing_ok=True)


def remove_job_files(job: Job) -> None:
    if job.dir.exists():
        for entry in job.dir.iterdir():
            entry.unlink(missing_ok=True)
        job.dir.rmdir()


def view_path(job: Job, view: str, suffix: str) -> Path:
    return job.dir / f"{view}.{suffix}"


def available_views(job: Job) -> dict[str, bool]:
    return {
        view: view_path(job, view, "bin").exists() and view_path(job, view, "json").exists()
        for view in VIEWS
    }


def _run_job(job: Job, input_path: Path) -> None:
    def progress(stage: str, percent: int, _message: str) -> None:
        job.stage = stage
        job.progress = int(percent)

    with _pipeline_gate:
        try:
            summary = run_pipeline(input_path, job.dir, progress)
            job.points = int(summary["points_total"])
            job.progress = 100
            job.stage = "done"
            job.done = True
        except Exception as exc:  # keep failure visible in job status
            job.error = f"{type(exc).__name__}: {exc}"
            job.stage = "error"


async def finish_upload(job: Job) -> None:
    """Assemble chunks, validate the LASF magic, then start the demo pipeline."""
    target = await asyncio.to_thread(assemble, job)

    if await asyncio.to_thread(read_magic, target) != MAGIC:
        await asyncio.to_thread(remove_job_files, job)
        job.error = "not a LAS/LAZ file — missing LASF header"
        raise ValueError(job.error)

    job.points = await asyncio.to_thread(read_point_count, target)
    await asyncio.to_thread(remove_chunk_files, job)
    job.stage = "queued"
    job.progress = 0
    threading.Thread(
        target=_run_job,
        args=(job, target),
        name=f"lidar-{job.id[:8]}",
        daemon=True,
    ).start()
