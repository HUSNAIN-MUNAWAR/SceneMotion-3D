from pathlib import Path
from threading import Thread
from backend.app.services.job_store import job_store, JobRecord
from backend.app.services.storage import LocalStorage
from backend.app.core.config import get_settings
from backend.app.core.security import validate_video_path, safe_child_path
from workers.pipeline_worker import run_pipeline_job

storage = LocalStorage()


class _JobCancelled(Exception):
    """Internal control flow used to stop a local worker at a stage boundary."""


def effective_job_config(config: dict | None = None) -> dict:
    """Apply the configured provider default without overwriting an explicit request."""
    effective = dict(config or {})
    if not effective.get("depth_provider"):
        effective["depth_provider"] = get_settings().depth_provider
    return effective


def create_job_for_video(video_path: Path, config: dict | None = None) -> JobRecord:
    validate_video_path(video_path)
    effective_config = effective_job_config(config)
    job_id, out = storage.new_job_dir("job")
    job = JobRecord(job_id=job_id, video_path=video_path, output_dir=out)
    job_store.add(job)
    if effective_config.get("dry_run"):
        job_store.update(
            job_id, status="queued", stage="dry_run", message="Dry-run job created without starting worker thread."
        )
        return job

    def progress_cb(progress: int, stage: str, message: str = "") -> None:
        if job.cancel_event.is_set():
            raise _JobCancelled
        job_store.update(job_id, progress=progress, stage=stage, message=message, status="running")

    def target():
        try:
            if job.cancel_event.is_set():
                raise _JobCancelled
            job_store.update(job_id, status="running", stage="starting", progress=1)
            metrics = run_pipeline_job(video_path, out, effective_config, progress_cb=progress_cb)
            if job.cancel_event.is_set():
                raise _JobCancelled
            job_store.update(
                job_id,
                status="completed",
                progress=100,
                stage="completed",
                metrics=metrics,
                warnings=metrics.get("warnings", []),
            )
        except _JobCancelled:
            job_store.update(
                job_id,
                status="cancelled",
                stage="cancelled",
                message="Cancellation requested; the local worker stopped at a stage boundary.",
            )
        except Exception as exc:  # defensive API boundary
            if job.cancel_event.is_set():
                job_store.update(
                    job_id,
                    status="cancelled",
                    stage="cancelled",
                    message="Cancellation requested; the local worker stopped at a stage boundary.",
                )
            else:
                job_store.update(job_id, status="failed", error=str(exc), stage="failed", message=str(exc))

    Thread(target=target, daemon=True).start()
    return job


def get_sample_path(sample_name: str) -> Path:
    settings = get_settings()
    path = safe_child_path(settings.sample_dir, sample_name)
    validate_video_path(path)
    return path
